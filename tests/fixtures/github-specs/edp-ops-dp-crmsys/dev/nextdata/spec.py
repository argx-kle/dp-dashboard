"""Made-up spec: a source-aligned product with no data product inputs."""
import os

from nxd.spec import Predicate, data_product, source_aligned_input

_ENVIRONMENT = os.environ.get("EDP_ENVIRONMENT", "dev")
_CONTROL_GLOSSARY = f"/app/data-product/{_ENVIRONMENT}/dp-gov-data-control-framework#/terms"

spec = (
    data_product(name="dp-ops-crmsys")
    .owner()
    .user("dpo.crm@example.test")
    .link(Predicate.GlossaryTerm, f"{_CONTROL_GLOSSARY}/data_product_type_DPT1_source_aligned")
    .link(Predicate.GlossaryTerm, f"{_CONTROL_GLOSSARY}/confidentiality_C3_confidential")
    .link(Predicate.GlossaryTerm, f"{_CONTROL_GLOSSARY}/consumer_type_CT3_both")
    .input("crm_accounts", source_aligned_input().connection("crm-system"))
)
