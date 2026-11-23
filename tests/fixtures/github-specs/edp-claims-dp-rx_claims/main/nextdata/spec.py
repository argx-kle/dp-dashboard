"""Made-up spec. Module constant form (an f-string with the environment), and a template placeholder nobody filled in."""
import os

from nxd.spec import data_product, data_product_input

_ENVIRONMENT = os.environ.get("EDP_ENVIRONMENT", "dev")
_CUBE = f"/data-product/{_ENVIRONMENT}/dp-ops-legacy-olap-cube#/output/port/snowflake"

spec = (
    data_product(name="dp-claims-rx-claims")
    .input("cube", data_product_input().source(_CUBE))
    .input("upstream", data_product_input().source("/data-product/<upstream-name>#/output/port/<port>"))
)

# Made-up owner metadata (item 1.3): it disagrees with EDP_OWNER_EMAIL of .nxd-params.json, which is used.
_METADATA = {"data_product_owner": "dpo.rx.spec@example.test"}
