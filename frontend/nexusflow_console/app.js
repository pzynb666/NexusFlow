const $ = (id) => document.getElementById(id);

let currentRun = null;
let stream = null;
let lastEvent = 0;
let selectionVersion = 0;
let refreshVersion = 0;
let graphEdges = [];
let eventLines = [];
let graphSignature = "";

const labels = {
    queued: "等待执行",
    running: "执行中",
    succeeded: "执行成功",
    failed: "失败",
    interrupted: "已中断",
    saved: "已持久化",
    success: "成功",
    pending: "未确认",
    blocked: "阻塞",
    unknown: "未确认"
};

async function api(path, options = {}) {

    const response = await fetch(path, options);

    const data = await response.json();

    if (!response.ok) {

        throw new Error(

            typeof data.detail === "string"

                ? data.detail

                : JSON.stringify(data.detail || data)

        );
    }

    return data;
}


function notice(message) {

    $("notice").textContent = message;

}


async function checkHealth() {

    try {

        await api("/health");

        $("connection").textContent = "Backend Online";

        $("connection").className = "connection online";

    } catch (error) {

        $("connection").textContent = "Backend Offline";

        $("connection").className = "connection offline";

    }
}


function setStatus(status) {

    $("status").textContent = labels[status] || status;

    $("status").className = `badge ${status}`;

    $("resume").disabled = status !== "interrupted";

}


async function loadRuns() {

    try {

        const runs = await api("/api/runs?limit=30");

        const container = $("run-list");

        container.replaceChildren();

        if (!runs.length) {

            container.textContent = "暂无任务";

            return;
        }

        for (const run of runs) {

            const button = document.createElement("button");

            button.type = "button";

            button.className = "run-item";

            if (run.run_id === currentRun) {

                button.classList.add("active");

            }

            const title = document.createElement("strong");

            title.textContent = run.goal;

            const status = document.createElement("small");

            status.textContent =

                `${labels[run.status] || run.status} · ${run.mode}`;

            const id = document.createElement("small");

            id.textContent = run.run_id;

            button.append(title, status, id);

            button.addEventListener("click", () => {

                selectRun(run.run_id);

            });

            container.appendChild(button);

        }

    } catch (error) {

        notice(error.message);

    }
}


function appendEvent(message) {

    eventLines.push(message);

    if (eventLines.length > 300) {

        eventLines = eventLines.slice(-300);

    }

    const log = $("event-log");

    log.textContent = eventLines.join("\n");

    log.scrollTop = log.scrollHeight;

}


function closeStream() {

    if (stream) {

        stream.close();

        stream = null;
    }
}


let refreshTimer = null;

function scheduleRefresh() {

    clearTimeout(refreshTimer);

    refreshTimer = setTimeout(

        refreshRun,

        200

    );
}


function openStream() {

    closeStream();

    const runId = currentRun;

    if (!runId) {

        return;
    }

    const source = new EventSource(

        `/api/runs/${encodeURIComponent(runId)}`

        + `/stream?after=${lastEvent}`

    );

    stream = source;

    source.onmessage = (event) => {

        if (stream !== source || currentRun !== runId) {

            return;
        }

        const data = JSON.parse(event.data);

        const id = Number(data.event_id);

        if (id <= lastEvent) {

            return;
        }

        lastEvent = id;

        appendEvent(

            `#${id} ${data.event} `

            + JSON.stringify(data.data)

        );

        scheduleRefresh();

    };

    source.addEventListener("end", (event) => {

        if (stream !== source) {

            return;
        }

        const data = JSON.parse(event.data);

        appendEvent(`STREAM_END: ${data.status}`);

        closeStream();

        refreshRun();

        loadRuns();

    });

    source.onerror = () => {

        if (stream === source) {

            notice(

                "实时事件连接中断，浏览器将尝试重连"

            );
        }
    };
}


async function selectRun(runId) {

    selectionVersion += 1;

    currentRun = runId;

    lastEvent = 0;

    eventLines = [];

    graphSignature = "";

    $("run-id").textContent = runId;

    $("event-log").textContent = "正在读取事件...";

    $("result").textContent = "正在读取结果...";

    $("model-calls").textContent = "—";

    $("task-count").textContent = "—";

    $("tokens").textContent = "—";

    $("remaining").textContent = "—";

    setStatus("loading");

    renderGraph({ nodes: [], edges: [] });

    closeStream();

    openStream();

    await refreshRun();

    await loadRuns();

}


async function refreshRun() {

    if (!currentRun) {

        return;
    }

    const runId = currentRun;

    const selection = selectionVersion;

    const refresh = ++refreshVersion;

    const root = `/api/runs/${encodeURIComponent(runId)}`;

    try {

        const [record, graph, metrics] = await Promise.all([

            api(root),

            api(`${root}/graph`),

            api(`${root}/metrics`)

        ]);

        if (

            selection !== selectionVersion

            || refresh !== refreshVersion

            || runId !== currentRun

        ) {

            return;
        }

        setStatus(record.status);

        $("phase").textContent =

            `Phase: ${record.phase || "waiting"}`

            + `  |  Revision: ${record.revision ?? "—"}`;

        $("model-calls").textContent =

            metrics.model_calls_started ?? 0;

        $("task-count").textContent =

            `${record.saved_tasks.length}/${graph.nodes.length || "?"}`;

        $("tokens").textContent =

            metrics.known_tokens ?? 0;

        $("remaining").textContent =

            record.budget?.remaining ?? "—";

        $("result").textContent = record.result

            ? JSON.stringify(record.result, null, 2)

            : record.error || "尚未完成工作流";

        renderGraph(graph);

    } catch (error) {

        if (runId === currentRun) {

            notice(error.message);

        }
    }
}


function calculateLevels(nodes) {

    const depth = new Map();

    const pending = [...nodes];

    while (pending.length) {

        let changed = false;

        for (let i = pending.length - 1; i >= 0; i--) {

            const node = pending[i];

            if (

                node.depends_on.every(

                    (id) => depth.has(id)

                )

            ) {

                const level = node.depends_on.length

                    ? Math.max(

                        ...node.depends_on.map(

                            (id) => depth.get(id)

                        )

                    ) + 1

                    : 0;

                depth.set(node.id, level);

                pending.splice(i, 1);

                changed = true;

            }
        }

        if (!changed) {

            throw new Error("无法计算DAG层级");

        }
    }

    return depth;
}


function renderGraph(graph) {

    const signature = JSON.stringify(graph);

    if (signature === graphSignature) {

        return;
    }

    graphSignature = signature;

    graphEdges = graph.edges;

    const container = $("graph-nodes");

    container.replaceChildren();

    if (!graph.nodes.length) {

        container.textContent = "等待Planner生成任务图";

        drawEdges();

        return;
    }

    let depths;

    try {

        depths = calculateLevels(graph.nodes);

    } catch (error) {

        container.textContent = error.message;

        drawEdges();

        return;
    }

    const levels = new Map();

    for (const node of graph.nodes) {

        const level = depths.get(node.id);

        if (!levels.has(level)) {

            levels.set(level, []);

        }

        levels.get(level).push(node);

    }

    for (

        const level of [...levels.keys()].sort(

            (a, b) => a - b

        )

    ) {

        const row = document.createElement("div");

        row.className = "graph-level";

        for (const node of levels.get(level)) {

            const box = document.createElement("div");

            box.className = "graph-node";

            if (["saved", "success", "failed"].includes(node.status)) {

                box.classList.add(node.status);

            }

            box.dataset.nodeId = node.id;

            const title = document.createElement("strong");

            title.textContent = node.id;

            const action = document.createElement("span");

            action.textContent = node.action;

            const status = document.createElement("small");

            status.textContent = labels[node.status] || node.status;

            box.append(title, action, status);

            row.appendChild(box);

        }

        container.appendChild(row);

    }

    requestAnimationFrame(drawEdges);

}


function drawEdges() {

    const svg = $("graph-edges");

    const stage = $("graph-stage");

    const stageRect = stage.getBoundingClientRect();

    const nodes = new Map(

        [...stage.querySelectorAll("[data-node-id]")]

            .map((node) => [

                node.dataset.nodeId,

                node

            ])

    );

    svg.replaceChildren();

    svg.setAttribute(

        "viewBox",

        `0 0 ${stageRect.width} ${stageRect.height}`

    );

    for (const edge of graphEdges) {

        const source = nodes.get(edge.source);

        const target = nodes.get(edge.target);

        if (!source || !target) {

            continue;
        }

        const a = source.getBoundingClientRect();

        const b = target.getBoundingClientRect();

        const x1 = a.left + a.width / 2 - stageRect.left;

        const y1 = a.bottom - stageRect.top;

        const x2 = b.left + b.width / 2 - stageRect.left;

        const y2 = b.top - stageRect.top;

        const middle = (y1 + y2) / 2;

        const path = document.createElementNS(

            "http://www.w3.org/2000/svg",

            "path"

        );

        path.setAttribute(

            "d",

            `M ${x1} ${y1} V ${middle} H ${x2} V ${y2}`

        );

        path.setAttribute("stroke", "#a3afbe");

        path.setAttribute("stroke-width", "1.5");

        path.setAttribute("fill", "none");

        svg.appendChild(path);

        const arrow = document.createElementNS(

            "http://www.w3.org/2000/svg",

            "path"

        );

        arrow.setAttribute(

            "d",

            `M ${x2 - 4} ${y2 - 6}`

            + ` L ${x2} ${y2}`

            + ` L ${x2 + 4} ${y2 - 6}`

        );

        arrow.setAttribute("stroke", "#a3afbe");

        arrow.setAttribute("fill", "none");

        svg.appendChild(arrow);

    }
}


$("run-form").addEventListener("submit", async (event) => {

    event.preventDefault();

    const submit = $("submit");

    submit.disabled = true;

    try {

        const orders = $("orders").value.split(",").map(

            (value) => value.trim()

        );

        if (

            orders.some((value) => !/^\d+$/.test(value))

        ) {

            throw new Error("订单金额必须是整数分");

        }

        const payload = {

            goal: $("goal").value.trim(),

            orders: orders.map(Number),

            paid_cents: $("paid").valueAsNumber,

            budget_microyuan: $("budget").valueAsNumber,

            mode: $("mode").value,

            fault: $("fault").value

        };

        const result = await api("/api/runs", {

            method: "POST",

            headers: {

                "Content-Type": "application/json"

            },

            body: JSON.stringify(payload)

        });

        notice("工作流已成功提交");

        await selectRun(result.run_id);

    } catch (error) {

        notice(error.message);

    } finally {

        submit.disabled = false;

    }
});


$("resume").addEventListener("click", async () => {

    if (!currentRun) {

        return;
    }

    const runId = currentRun;

    $("resume").disabled = true;

    try {

        await api(

            `/api/runs/${encodeURIComponent(runId)}/resume`,

            { method: "POST" }

        );

        if (runId === currentRun) {

            appendEvent("RESUME REQUESTED");

            openStream();

            await refreshRun();

        }

        await loadRuns();

    } catch (error) {

        notice(error.message);

        await refreshRun();

    }
});


$("mode").addEventListener("change", () => {

    const live = $("mode").value === "live";

    if (live) {

        $("fault").value = "none";

    }

    $("fault").disabled = live;

});


$("refresh-list").addEventListener("click", loadRuns);


$("clear-log").addEventListener("click", () => {

    eventLines = [];

    $("event-log").textContent = "";

});


new ResizeObserver(drawEdges).observe($("graph-stage"));


checkHealth();

loadRuns();

setInterval(checkHealth, 5000);

setInterval(loadRuns, 4000);

setInterval(refreshRun, 2000);