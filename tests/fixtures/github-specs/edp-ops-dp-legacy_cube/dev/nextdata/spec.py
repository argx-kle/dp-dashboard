"""Made-up spec, default branch dev. Environment default form; no classification terms."""
import os

from edp_platform import edp
from nxd.spec import data_product_input

CRM_SOURCE = os.environ.get("LEGACY_CUBE_CRM_SOURCE", "/data-product/dp-ops-crmsys#/output/port/snowflake")

spec = edp.data_product().input("crm", data_product_input().source(CRM_SOURCE))
