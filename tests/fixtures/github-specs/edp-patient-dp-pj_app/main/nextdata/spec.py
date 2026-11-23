"""Made-up spec. Local helper form: one helper call per upstream."""
import os

from nxd.spec import data_product, data_product_input

_ENVIRONMENT = os.environ.get("EDP_ENVIRONMENT", "dev")


def _upstream(product, port="api"):
    return data_product_input().source(f"/data-product/{_ENVIRONMENT}/{product}#/output/port/{port}")


spec = data_product(name="dp-patient-pj-app").input("journeys", _upstream("dp-patient-journey-insights"))
