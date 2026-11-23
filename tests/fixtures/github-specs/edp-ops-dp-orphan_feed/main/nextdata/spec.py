"""Made-up spec. Reads a product that has no repository."""
from nxd.spec import data_product, data_product_input

spec = data_product(name="dp-ops-orphan-feed").input("ghost", data_product_input().source("/data-product/dp-ops-ghost-feed#/output/port/files"))
