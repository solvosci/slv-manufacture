# © 2026 Solvos Consultoría Informática (<http://www.solvos.es>)
# License LGPL-3 - See http://www.gnu.org/licenses/lgpl-3.0.html
from odoo.exceptions import UserError
from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestMrpProductionChangeProduct(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        product_model = cls.env["product.product"]
        cls.component = product_model.create({"name": "Component", "type": "product"})
        cls.old_product = product_model.create(
            {"name": "Old Product", "type": "product", "tracking": "lot"}
        )
        cls.new_product = product_model.create(
            {"name": "New Product", "type": "product", "tracking": "lot"}
        )
        cls.old_bom = cls._create_bom(cls.old_product)
        cls.new_bom = cls._create_bom(cls.new_product)
        cls.production = cls._create_production(cls.old_product, 5)
        # Quantity producing reached, so the order is ready to be closed
        cls.production.qty_producing = 5
        assert cls.production.state == "to_close"
        cls.finished_move = cls.production.move_finished_ids.filtered(
            lambda m: m.product_id == cls.old_product
        )

    @classmethod
    def _create_bom(cls, product):
        return cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": product.product_tmpl_id.id,
                "product_qty": 1,
                "type": "normal",
                "bom_line_ids": [
                    (0, 0, {"product_id": cls.component.id, "product_qty": 1})
                ],
            }
        )

    @classmethod
    def _create_production(cls, product, qty):
        production_form = Form(cls.env["mrp.production"])
        production_form.product_id = product
        production_form.product_qty = qty
        production = production_form.save()
        production.action_confirm()
        return production

    def _create_finished_line(self, lot=None):
        move = self.finished_move
        return self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": move.product_id.id,
                "product_uom_id": move.product_uom.id,
                "qty_done": self.production.qty_producing,
                "location_id": move.location_id.id,
                "location_dest_id": move.location_dest_id.id,
                "lot_id": lot.id if lot else False,
            }
        )

    def _create_lot(self, product, name="LOT-1"):
        return self.env["stock.production.lot"].create(
            {
                "name": name,
                "product_id": product.id,
                "company_id": self.production.company_id.id,
            }
        )

    def _set_production_lot(self):
        lot = self._create_lot(self.old_product)
        line = self._create_finished_line(lot=lot)
        self.production.lot_producing_id = lot
        return lot, line

    def _create_chained_move(self, orig_move, state="draft"):
        return self.env["stock.move"].create(
            {
                "name": "Chained move",
                "product_id": orig_move.product_id.id,
                "product_uom": orig_move.product_uom.id,
                "product_uom_qty": orig_move.product_uom_qty,
                "location_id": orig_move.location_dest_id.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "move_orig_ids": [(4, orig_move.id)],
                "state": state,
            }
        )

    def _create_wizard(self, **vals):
        values = {
            "production_id": self.production.id,
            "new_product_id": self.new_product.id,
        }
        values.update(vals)
        return self.env["mrp.production.change.product"].create(values)

    def _get_change_messages(self):
        return self.production.message_ids.filtered(
            lambda m: "Product changed" in (m.body or "")
        )

    def test_open_wizard(self):
        action = self.production.action_open_change_product_wizard()
        self.assertEqual(action["res_model"], "mrp.production.change.product")
        self.assertEqual(action["context"]["default_production_id"], self.production.id)

    def test_open_wizard_not_to_close(self):
        production = self._create_production(self.old_product, 3)
        self.assertNotEqual(production.state, "to_close")
        with self.assertRaises(UserError):
            production.action_open_change_product_wizard()

    def test_confirm_not_to_close(self):
        production = self._create_production(self.old_product, 3)
        wizard = self._create_wizard(production_id=production.id)
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(production.product_id, self.old_product)

    def test_default_bom(self):
        wizard = self._create_wizard()
        self.assertEqual(wizard.bom_id, self.new_bom)

    def test_change_product(self):
        line = self._create_finished_line()
        raw_moves = self.production.move_raw_ids
        wizard = self._create_wizard()
        wizard.action_confirm()
        self.assertEqual(self.production.product_id, self.new_product)
        self.assertEqual(self.production.bom_id, self.new_bom)
        self.assertEqual(self.production.state, "to_close")
        self.assertEqual(self.finished_move.product_id, self.new_product)
        self.assertEqual(line.product_id, self.new_product)
        self.assertEqual(line.qty_done, 5)
        # Components remain untouched
        self.assertEqual(self.production.move_raw_ids, raw_moves)
        self.assertEqual(raw_moves.product_id, self.component)

    def test_change_product_without_bom(self):
        product = self.env["product.product"].create(
            {"name": "Product without BoM", "type": "product"}
        )
        wizard = self._create_wizard(new_product_id=product.id)
        self.assertFalse(wizard.bom_id)
        wizard.action_confirm()
        self.assertEqual(self.production.product_id, product)
        self.assertFalse(self.production.bom_id)

    def test_wrong_bom(self):
        wizard = self._create_wizard(bom_id=self.old_bom.id)
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(self.production.product_id, self.old_product)

    def test_chatter_default(self):
        wizard = self._create_wizard()
        self.assertFalse(wizard.log_in_chatter)
        wizard.action_confirm()
        self.assertFalse(self._get_change_messages())

    def test_chatter_logged(self):
        wizard = self._create_wizard(log_in_chatter=True)
        wizard.action_confirm()
        self.assertEqual(len(self._get_change_messages()), 1)

    def test_lot_changes_product(self):
        lot, line = self._set_production_lot()
        self._create_wizard().action_confirm()
        self.assertEqual(lot.product_id, self.new_product)
        self.assertEqual(self.production.lot_producing_id, lot)
        self.assertEqual(line.product_id, self.new_product)
        self.assertEqual(line.lot_id, lot)

    def test_lot_already_exists_for_lot_tracking(self):
        lot, line = self._set_production_lot()
        existing_lot = self._create_lot(self.new_product, name=lot.name)
        self._create_wizard().action_confirm()
        self.assertEqual(lot.product_id, self.old_product)
        self.assertEqual(self.production.lot_producing_id, existing_lot)
        self.assertEqual(line.lot_id, existing_lot)

    def test_lot_already_exists_for_serial_tracking(self):
        lot, line = self._set_production_lot()
        self._create_lot(self.new_product, name=lot.name)
        self.new_product.tracking = "serial"
        wizard = self._create_wizard()
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(self.production.product_id, self.old_product)
        self.assertEqual(line.product_id, self.old_product)

    def test_lot_serial_tracking_not_existing(self):
        lot, line = self._set_production_lot()
        self.new_product.tracking = "serial"
        self._create_wizard().action_confirm()
        self.assertEqual(lot.product_id, self.new_product)
        self.assertEqual(self.production.lot_producing_id, lot)

    def test_lot_cleared_for_untracked_product(self):
        lot, line = self._set_production_lot()
        self.new_product.tracking = "none"
        self._create_wizard().action_confirm()
        self.assertEqual(lot.product_id, self.old_product)
        self.assertFalse(self.production.lot_producing_id)
        self.assertFalse(line.lot_id)
        self.assertEqual(line.product_id, self.new_product)

    def test_chained_moves(self):
        chained_move = self._create_chained_move(self.finished_move)
        chained_move_2 = self._create_chained_move(chained_move, state="confirmed")
        self._create_wizard().action_confirm()
        self.assertEqual(self.finished_move.product_id, self.new_product)
        self.assertEqual(chained_move.product_id, self.new_product)
        self.assertEqual(chained_move_2.product_id, self.new_product)

    def test_chained_move_started(self):
        chained_move = self._create_chained_move(self.finished_move)
        chained_move_2 = self._create_chained_move(chained_move, state="assigned")
        wizard = self._create_wizard()
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(self.production.product_id, self.old_product)
        self.assertEqual(self.finished_move.product_id, self.old_product)
        self.assertEqual(chained_move.product_id, self.old_product)
        self.assertEqual(chained_move_2.product_id, self.old_product)
