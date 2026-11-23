"""Made-up spec on main only (the default branch dev has none): read from main."""
from nxd.spec import data_product, data_product_input

spec = data_product(name="dp-hcp-survey-test").input("hcp", data_product_input().source("/data-product/dp-hcp-hcp-master#/output/port/snowflake"))
