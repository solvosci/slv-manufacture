# Copyright 2026 Solvos Consultoría Informática
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _get_step_review_fields(self):
        return {
            'pre_prod': 'mrp_logistics_review',
            'in_process': 'mrp_production_review',
            'post_prod': 'mrp_consumption_review',
        }

    def _action_done(self):
        res = super()._action_done()
        review_fields = self._get_step_review_fields()
        self._reset_checks_of_returned_moves(list(review_fields.values()))
        self._sync_post_prod_consumption()
        for picking in self.filtered(lambda p: p.mrp_step in review_fields):
            step = picking.mrp_step
            done_moves = picking.move_lines.filtered(
                lambda m: m.state == 'done'
                and m.quantity_done > 0
                and not m.origin_returned_move_id
                and m._is_reviewable_in_step(step)
            )
            raw_moves = done_moves._get_production_raw_moves()
            review_field = review_fields[step]
            if review_field in raw_moves._fields:
                for raw_move in raw_moves:
                    if raw_move._is_fully_delivered_in_step(step):
                        raw_move._get_sibling_raw_moves().write({review_field: True})
        return res

    def _sync_post_prod_consumption(self):
        """Keep the consumption of the MO components equal to what is in the
        post-production location after a delivery into it, a return from it or a
        new delivery of what was returned."""
        done_moves = self.move_lines.filtered(lambda m: m.state == 'done' and m.quantity_done > 0)
        post_prod_moves = done_moves._get_returned_chain_roots().filtered(
            lambda m: m.picking_id.mrp_step == 'post_prod'
        )
        raw_moves = post_prod_moves._get_production_raw_moves()
        raw_moves._get_all_sibling_raw_moves().filtered(
            lambda m: m.state not in ('done', 'cancel')
        )._sync_consumption()

    def _reset_checks_of_returned_moves(self, review_fields):
        """A return unchecks all review checks on all sibling raw moves of the
        affected component in the MO, regardless of the step it returns to."""
        steps = self._get_step_review_fields()
        returned_moves = self.move_lines.filtered(
            lambda m: m.state == 'done' and m.quantity_done > 0
        ).origin_returned_move_id.filtered(lambda m: m.picking_id.mrp_step in steps)
        raw_moves = returned_moves._get_production_raw_moves()
        all_siblings = raw_moves.browse()
        for raw_move in raw_moves:
            all_siblings |= raw_move._get_sibling_raw_moves()
        all_siblings._reset_review_checks(review_fields)
