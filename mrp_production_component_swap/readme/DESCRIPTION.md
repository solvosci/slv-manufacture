Adds a button to each component line of a manufacturing order that opens
a list of product variants of the same category and product template. From that list a variant can be used to:

- **Substitute** the line's component: the line keeps its quantity and
  unit, only the product changes. Only available while the component has
  no transfer yet (draft orders, or 1 step manufacturing).
- **Add** a new component line for that product, so its quantity can be
  set by hand.

In 2 and 3 step manufacturing, the component picking transfer also gets a
button to choose which lots of each component are reserved.
