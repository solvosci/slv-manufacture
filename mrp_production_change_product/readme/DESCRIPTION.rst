This module adds a wizard to change the product of a manufacturing order that
is in state *To Close*.

The wizard updates the finished product of the order, its bill of materials
(proposing the default one of the new product), the finished product move and
its lines, and the moves chained to it (which must not have started yet). Only
products with a unit of measure of the same category as the order are allowed.

The produced lot, if any, is moved to the new product. If a lot with the same
name already exists for the new product, it is used instead (an error is raised
if the product is tracked by serial number). If the new product is not tracked,
the lot is just cleared. Components are not modified.

Optionally, the change can be logged in the order chatter.
