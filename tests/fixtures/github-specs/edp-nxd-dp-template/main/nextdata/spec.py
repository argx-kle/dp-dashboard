"""Made-up spec, main: an older version with classification terms. Not read: the default branch has a spec."""
from nxd.spec import Predicate, data_product

spec = (
    data_product(name="dp-nxd-template")
    .link(Predicate.GlossaryTerm, "/terms/data_product_type_DPT1_source_aligned")
    .link(Predicate.GlossaryTerm, "/terms/confidentiality_C3_confidential")
)
