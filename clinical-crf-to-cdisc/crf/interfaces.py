from typing import Protocol, Literal
from .models import Registry, Versions


class RegistryStage(Protocol):
    target: Literal["CDASH_WORD", "SDTM_ACRF", "UNIQUE_WORD", "INDEPENDENT_QC"]
    versions: Versions

    def run(self, registry: Registry, original: bytes) -> bytes: ...


def check_stage(stage: RegistryStage, registry: Registry):
    if stage.versions != registry.versions:
        raise ValueError("版本配置不一致")
    if stage.target == "SDTM_ACRF" and not registry.versions.SDTMIG:
        raise ValueError("缺少 SDTMIG 版本")
    list(registry.rows())
