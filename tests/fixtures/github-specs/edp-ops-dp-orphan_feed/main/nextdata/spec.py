"""Made-up spec. Reads a product that has no repository."""
from nxd.spec import data_product, data_product_input

spec = data_product(name="dp-ops-orphan-feed").input("ghost", data_product_input().source("/data-product/dp-ops-ghost-feed#/output/port/files"))

# Made-up access list and consumers (item 1.3): people, never read as an owner.
_MCP_CONSUMERS = ["made.up.consumer@example.test", "argx-made-up-consumer"]
_ACCESS = data_product_access().user("made.up.reader@example.test")
