"""Made-up layout module: the upstream products, as output port URLs."""
import os

_ENVIRONMENT = os.environ.get("EDP_ENVIRONMENT", "dev")


def output_port_url(product: str, port: str) -> str:
    return f"/data-product/{_ENVIRONMENT}/{product}#/output/port/{port}"


UPSTREAM = {
    "hcp_master": output_port_url("dp-hcp-hcp-master", "snowflake"),
}
