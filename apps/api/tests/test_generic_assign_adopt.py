"""Affectation generique d'une commande deja traitee par l'ancien circuit H2 : reprise ou refus clair.

Tests unitaires sans base de donnees (fonctions SQL remplacees par des doublures).
"""
from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from backoffice import generic_supervisor_workflow as wf

AGENT = "f5bdfd9d-1702-47df-b024-40f0a3ac0d52"
OTHER = "00000000-0000-0000-0000-000000000001"
BEACON = "180de5be-3caa-412f-ac55-bbfe2422b5a5"
WHEN = datetime(2026, 12, 1, 17, 0, 41, tzinfo=timezone.utc)

TASK = {
    "id": "task-1", "request_id": "req-1", "reference": "REQ-2026-000002",
    "request_status": "approved", "source_type": "customer_order",
}


def legacy(status="planned", agent=AGENT, beacon=BEACON, scheduled=WHEN):
    return {"id": "leg-1", "status": status, "beacon_id": beacon,
            "assigned_agent_id": agent, "scheduled_at": scheduled, "completed_at": None}


def stock(status="assigned", agent=AGENT):
    return {"id": BEACON, "public_number": "CKY10-582742646", "status": status,
            "assigned_agent_id": agent}


class AdoptLegacyTests(unittest.TestCase):
    def _run(self, leg, beacon=None, rowcount=1):
        cursor = MagicMock()
        cursor.rowcount = rowcount
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(wf, "connection", conn), \
             patch.object(wf, "_load_stock_beacon_for_update", return_value=beacon or stock()), \
             patch.object(wf, "_set_request_in_progress") as in_progress, \
             patch.object(wf, "_insert_audit") as audit:
            result = wf._adopt_legacy_customer_order_assignment(
                task=TASK, legacy=leg, actor_id="actor-1", agent_id=AGENT)
        return result, cursor, in_progress, audit

    def test_planned_same_agent_is_adopted_with_legacy_schedule(self):
        result, cursor, in_progress, audit = self._run(legacy("planned"))
        self.assertTrue(result["adopted_legacy"])
        self.assertEqual(result["status"], "planned")
        self.assertEqual(result["beacon_id"], BEACON)
        self.assertEqual(result["public_number"], "CKY10-582742646")
        params = cursor.execute.call_args.args[1]
        self.assertEqual(params, [BEACON, AGENT, WHEN, "planned", "task-1"])
        in_progress.assert_called_once_with(request_id="req-1")
        self.assertEqual(audit.call_args.kwargs["action"], "installation_task.adopt_legacy_h2.supervisor.v1")

    def test_assigned_without_date_stays_assigned(self):
        result, cursor, _, _ = self._run(legacy("assigned", scheduled=None))
        self.assertEqual(result["status"], "assigned")
        self.assertEqual(cursor.execute.call_args.args[1][2], None)

    def test_other_agent_is_refused_with_clear_message(self):
        with self.assertRaises(wf.PhysicalWorkflowStateError) as ctx:
            self._run(legacy("planned", agent=OTHER))
        self.assertIn("autre agent", str(ctx.exception))

    def test_cancelled_legacy_is_refused_with_status(self):
        with self.assertRaises(wf.PhysicalWorkflowStateError) as ctx:
            self._run(legacy("cancelled", agent=None, beacon=None, scheduled=None))
        self.assertIn("cancelled", str(ctx.exception))

    def test_inconsistent_beacon_is_refused(self):
        with self.assertRaises(wf.PhysicalWorkflowStateError):
            self._run(legacy("planned"), beacon=stock(status="available", agent=None))

    def test_concurrent_change_is_refused(self):
        with self.assertRaises(wf.PhysicalWorkflowStateError):
            self._run(legacy("planned"), rowcount=0)


class AssignEntryTests(unittest.TestCase):
    def _task(self):
        return {**TASK, "status": "pending"}

    def test_assign_delegates_when_legacy_not_pending(self):
        with patch.object(wf, "_load_task_for_update", return_value=self._task()), \
             patch.object(wf, "_require_dispatchable_request"), \
             patch.object(wf, "_require_active_agent"), \
             patch.object(wf, "_assert_task_shape_for_initial_assignment"), \
             patch.object(wf, "_legacy_customer_order_pending", return_value=legacy("planned")), \
             patch.object(wf, "_adopt_legacy_customer_order_assignment", return_value={"adopted_legacy": True}) as adopt, \
             patch.object(wf, "_load_stock_beacon_for_update") as load_stock:
            result = wf.assign_generic_installation_task(
                installation_task_id="task-1", actor_id="actor-1", agent_id=AGENT, stock_beacon_id="stock-9")
        self.assertEqual(result, {"adopted_legacy": True})
        adopt.assert_called_once()
        load_stock.assert_not_called()  # le stock choisi n'est pas reserve


if __name__ == "__main__":
    unittest.main()
