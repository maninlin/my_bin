from dataclasses import dataclass, field


@dataclass
class CommandResult:
    ok: bool
    text: str
    readonly: bool = False
    show_ids: list[str] = field(default_factory=list)

    def as_response(self) -> str:
        prefix = "OK" if self.ok else "ERR"
        body = (self.text or "").rstrip()
        if not body:
            return prefix
        if body.startswith("OK") or body.startswith("ERR"):
            return body
        first, _, rest = body.partition("\n")
        if first.startswith("count=") or first.startswith("msg="):
            return f"{prefix} {body}" if not rest else f"{prefix} {first}\n{rest}"
        return f"{prefix} {body}" if "\n" not in body else f"{prefix}\n{body}"
