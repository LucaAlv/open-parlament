from typing import Any

from . import BaseComponent, REGISTRY


class SummariesComponent(BaseComponent):
    def enrich_report(self, report: dict[str, Any], ctx: dict[str, Any]) -> None:
        callback = ctx.get("reuse_existing_llm_summaries")
        if callback and ctx.get("summary_mode") == "reuse":
            callback(report, ctx.get("existing_report"))


COMPONENT = SummariesComponent(REGISTRY["summaries"])
