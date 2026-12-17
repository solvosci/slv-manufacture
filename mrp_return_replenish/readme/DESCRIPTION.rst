When components of a manufacturing order are returned to a location
flagged as "Replenish on return here", the returned quantity is
replenished in the first transfer of the order route (for example,
Stock → Pre-prod-check), reusing an open transfer if there is one or
creating a new one. The following steps of the route that were already
done are generated again for the returned quantity.

The location criterion is applied to the destination location of the
return transfer, not to the final destination location of each move.
Only returns of transfers related to a manufacturing order are affected.
