from pathlib import Path
from typing import Any

import dip_cache

from . import BaseComponent, REGISTRY


class BillsComponent(BaseComponent):
    def write_pages(self, output_dir: Path, ctx: dict[str, Any]) -> dict[str, Any]:
        bills = ctx["collect_bill_pages"](
            ctx["entries"],
            ctx.get("mp_lookup"),
            votes=ctx["read_law_votes"](ctx["database_path"]),
            dip_bulk_dir=output_dir / "data" / dip_cache.BULK_DIRNAME,
        )
        return ctx["write_bill_pages"](
            output_dir,
            bills,
            ctx.get("mp_lookup"),
            ctx["selection"],
            coverage=ctx["coverage"],
        )


COMPONENT = BillsComponent(REGISTRY["bills"])
