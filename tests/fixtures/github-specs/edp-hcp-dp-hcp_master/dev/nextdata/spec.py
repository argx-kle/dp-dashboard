"""Made-up spec, default branch dev. Literal form: the source names the producer."""
from nxd.spec import Predicate, data_product, data_product_input

_CONTROL_GLOSSARY = "/app/data-product/dev/dp-gov-data-control-framework#/terms"

spec = (
    data_product(name="dp-hcp-hcp-master")
    .owner().user(
        "argx-made-up-login",
        "dpo.hcp@example.test",
    )
    .link(Predicate.GlossaryTerm, f"{_CONTROL_GLOSSARY}/data_product_type_DPT2_aggregate")
    .link(Predicate.GlossaryTerm, f"{_CONTROL_GLOSSARY}/confidentiality_C2_internal")
    .input("crm_accounts", data_product_input().source("/data-product/dp-ops-crmsys#/output/port/snowflake"))
)
