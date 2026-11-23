"""Made-up spec. layout.py form: the inputs come from the UPSTREAM table of layout.py."""
from layout import UPSTREAM
from models import JourneyModel
from nxd.spec import Predicate, data_product, data_product_input

spec = (
    data_product(name="dp-patient-journey-insights")
    .link(Predicate.GlossaryTerm, "/terms/data_product_type_DPT3_consumer_aligned")
    .link(Predicate.GlossaryTerm, "/terms/confidentiality_C4_highly_sensitive")
)
for input_name, url in UPSTREAM.items():
    spec = spec.input(input_name, data_product_input().source(url).model(JourneyModel))
