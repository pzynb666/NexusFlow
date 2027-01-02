from copy import deepcopy

from app.verification.receipt import (
    make_receipt,
    receipt_valid
)

from app.recovery.dependency_analyzer import (
    affected_tasks
)


class RecoveryEngine:

    def __init__(
        self,
        graph,
        receipts=None
    ):

        self.graph = graph

        self.receipts = deepcopy(
            receipts or {}
        )

    def lookup(
        self,
        task_id,
        action,
        input_data
    ):

        receipt = self.receipts.get(
            task_id
        )

        if receipt is None:

            return False, None

        if not receipt_valid(
            receipt,
            task_id,
            action,
            input_data
        ):

            self.receipts.pop(
                task_id,
                None
            )

            return False, None

        return (
            True,
            deepcopy(receipt["output"])
        )

    def save(
        self,
        task_id,
        action,
        input_data,
        output
    ):

        receipt = make_receipt(
            task_id,
            action,
            input_data,
            output
        )

        self.receipts[task_id] = receipt

        return receipt

    def invalidate(self, failed_ids):

        affected = affected_tasks(
            self.graph,
            failed_ids
        )

        for task_id in affected:

            self.receipts.pop(
                task_id,
                None
            )

        return affected

    def snapshot(self):

        return deepcopy(self.receipts)