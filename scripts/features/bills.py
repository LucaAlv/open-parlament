from pathlib import Path
from typing import Any

from render.pages import bills as bills_page

from . import BaseComponent, REGISTRY


class BillsComponent(BaseComponent):
    def write_pages(self, output_dir: Path, ctx: dict[str, Any]) -> dict[str, Any]:
        return bills_page.write_bill_pages(
            output_dir,
            ctx["read_bills"](ctx["database_path"]),
            ctx.get("mp_lookup"),
            ctx["selection"],
            coverage=ctx["coverage"],
        )


COMPONENT = BillsComponent(REGISTRY["bills"])
