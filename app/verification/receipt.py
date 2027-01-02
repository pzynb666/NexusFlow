import json
import hashlib

from copy import deepcopy


def digest(value):

    canonical = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


def make_receipt(
    task_id,
    action,
    input_data,
    output
):

    output_copy = deepcopy(output)

    receipt = {
        "task_id": task_id,
        "action": action,
        "input_hash": digest(input_data),
        "output": output_copy,
        "output_hash": digest(output_copy)
    }

    receipt["receipt_hash"] = digest(receipt)

    return receipt


def receipt_valid(
    receipt,
    task_id,
    action,
    input_data
):

    try:

        if receipt["task_id"] != task_id:

            return False

        if receipt["action"] != action:

            return False

        if receipt["input_hash"] != digest(input_data):

            return False

        if receipt["output_hash"] != digest(
            receipt["output"]
        ):

            return False

        body = {
            key: value

            for key, value in receipt.items()

            if key != "receipt_hash"
        }

        return receipt["receipt_hash"] == digest(body)

    except (KeyError, TypeError, ValueError):

        return False