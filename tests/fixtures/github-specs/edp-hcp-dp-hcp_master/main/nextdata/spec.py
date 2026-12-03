"""Made-up spec, main: an older version. Not read, because the default branch (dev) has a spec."""
from nxd.spec import Predicate, data_product, data_product_input

spec = (
    data_product(name="dp-hcp-hcp-master")
    .link(Predicate.GlossaryTerm, "/terms/data_product_type_DPT1_source_aligned")
    .input("old_crm", data_product_input().source("/data-product/dp-ops-retired-crm#/output/port/snowflake"))
)
