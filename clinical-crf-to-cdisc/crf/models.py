from typing import Literal
from pydantic import BaseModel, ConfigDict, PositiveInt


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Versions(Record):
    CDASHIG: str = "2.3"
    SDTMIG: str | None = None


class Mapping(Record):
    STANDARD: Literal["CDASHIG", "SDTMIG"]
    VERSION: str
    DOMAIN: str
    VARIABLE: str
    MAPPING_TYPE: str
    MAPPING_RATIONALE: str


class Point(Record):
    DP_ID: str
    FIELD: str
    RESPONSE_TYPE: str
    RESPONSE_OPTIONS: list[str] = []
    UNIT: str = ""
    SUBMISSION_STATUS: str = "UNASSESSED"
    REVIEW_STATUS: str = "PENDING"
    REVISION: PositiveInt = 1
    mappings: list[Mapping] = []


class Occurrence(Record):
    DP_ID: str
    FORM_ID: str
    SECTION_ID: str
    FORM: str
    SECTION: str
    VISIT: str
    SOURCE_FILE: str
    SOURCE_PAGE: PositiveInt | None
    SOURCE_TABLE: str
    SOURCE_FIELD: str
    SOURCE_PROMPT: str
    LOCATION: str


class Registry(Record):
    study: str
    filename: str
    sha256: str
    versions: Versions = Versions()
    points: dict[str, Point] = {}
    occurrences: list[Occurrence] = []
    blocks: list[dict] = []
    issues: list[dict] = []

    def rows(self):
        for o in self.occurrences:
            p = self.points[o.DP_ID]
            row = o.model_dump() | p.model_dump(exclude={"mappings"})
            for m in p.mappings:
                if not m.VERSION or getattr(self.versions, m.STANDARD) != m.VERSION:
                    raise ValueError("标准版本不匹配")
            for prefix in ("CDASH", "SDTM"):
                for key in ("DOMAIN", "VARIABLE"):
                    row[prefix+"_"+key] = [getattr(m, key) for m in p.mappings
                                           if m.STANDARD == prefix+"IG"]
            for key in ("MAPPING_TYPE", "MAPPING_RATIONALE"):
                row[key] = [getattr(m, key) for m in p.mappings]
            yield row
