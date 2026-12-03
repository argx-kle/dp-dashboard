"""The two contracts in Python form.

Inbox rows are plain dataclasses filled by the readers after coercion.
Snapshot models are pydantic and mirror schema/snapshot.schema.json field for field
(tests/acceptance/test_schema.py checks the two never drift).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Inbox contract
# ---------------------------------------------------------------------------

GATES = ["G1", "G2", "G3", "G4", "G5", "G6"]
G5_PATHS = ["scope change", "bug fix"]


@dataclass
class DQItem:
    severity: Literal["blocker", "warning", "info"]
    rule: str
    message: str
    urn: str | None = None
    file: str | None = None
    row: int | None = None
    report_only: bool = False  # in dq-report.html only, never in the snapshot (e.g. OWNER_MISMATCH, item 1.3)


@dataclass
class SourceStatus:
    name: str
    file: str
    as_of: str
    status: Literal["ok", "missing"]
    rows: int


@dataclass
class Product:
    urn: str
    name: str
    domain: str  # domain id from registry/domains.yaml
    row: int
    dpo: str | None = None
    planned_next_gate_date: date | None = None
    planned_ga_date: date | None = None
    named_consumers: int = 0
    input_products: list[str] = field(default_factory=list)
    active_users_30d: int | None = None
    first_consumer_date: date | None = None
    dpo_comment: str | None = None
    reviewed_on: date | None = None
    cancelled_on: date | None = None


@dataclass
class GateEvent:
    urn: str
    gate: str
    date_passed: date
    row: int
    g5_path: str | None = None
    evidence_url: str | None = None


@dataclass
class Target:
    domain: str
    quarter: str
    certification_target: int
    row: int


@dataclass
class Capacity:
    domain: str
    week: str
    onboarded: int
    enrolled: int
    qualified: int
    row: int


@dataclass
class Inbox:
    products: list[Product] = field(default_factory=list)
    gate_events: list[GateEvent] = field(default_factory=list)
    targets: list[Target] = field(default_factory=list)
    capacity: list[Capacity] = field(default_factory=list)
    sources: list[SourceStatus] = field(default_factory=list)
    issues: list[DQItem] = field(default_factory=list)
    latest_mtime: float = 0.0

    @property
    def blockers(self) -> list[DQItem]:
        return [i for i in self.issues if i.severity == "blocker"]


# ---------------------------------------------------------------------------
# Snapshot contract (camelCase on purpose: these are the JSON names)
# ---------------------------------------------------------------------------


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SignOff(_Model):
    status: Literal["draft", "approved"]
    approvedBy: str | None = None
    approvedAt: str | None = None


class DomainInfo(_Model):
    id: str
    name: str
    area: str


class SourceInfo(_Model):
    name: str
    file: str
    asOf: str
    status: Literal["ok", "missing"]
    rows: int


CoverageKind = Literal["gates", "plans", "reviewed", "dpo", "usage", "consumers", "validation", "nextdata", "github"]


class MetricDefinition(_Model):
    id: str
    label: str
    shortLabel: str
    definition: str
    levels: list[Literal["org", "domain"]]
    unit: Literal["count", "days", "share", "people"]
    compareTo: Literal["target"] | None = None
    minN: int | None = None
    execTile: bool
    order: int
    coverage: CoverageKind | None = None


class FlagDefinition(_Model):
    code: str
    label: str
    level: Literal["domain", "product"]
    definition: str
    signal: Literal["red", "orange", "yellow"]


class RegistryInfo(_Model):
    metrics: list[MetricDefinition]
    flags: list[FlagDefinition]


Number = int | float


class MetricValue(_Model):
    id: str
    scope: str
    value: Number | None
    n: int | None = None
    values: list[Number] | None = None
    target: Number | None = None
    source: Literal["register", "self-reported", "snowflake", "nextdata", "validation", "github"]
    flag: Literal["BEHIND"] | None = None
    reason: str | None = None
    urns: list[str] | None = None


class GateRecord(_Model):
    gate: Literal["G1", "G2", "G3", "G4", "G5", "G6"]
    date: str
    iteration: int
    g5Path: Literal["scope change", "bug fix"] | None = None
    evidenceUrl: str | None = None


class PlannedGate(_Model):
    gate: Literal["G1", "G2", "G3", "G4", "G5", "G6"]
    plannedDate: str
    baselineDate: str
    slips: int
    overdueDays: int


class PlannedGA(_Model):
    plannedDate: str
    baselineDate: str
    slips: int


class SourcedNumber(_Model):
    value: Number
    source: Literal["self-reported", "snowflake"]


class SourcedDate(_Model):
    value: str
    source: Literal["self-reported", "snowflake"]


class ComponentScore(_Model):
    label: str
    score: Number


class ValidationSummary(_Model):
    lastRun: str
    p1Findings: int | None = None
    score: Number | None = None
    components: list[ComponentScore] | None = None
    ownerStatus: str | None = None
    keyids: list[str] | None = None


class NextDataDeployment(_Model):
    name: str
    env: str
    version: str
    state: str
    url: str | None = None


class NextDataSummary(_Model):
    names: list[str]
    runtime: str
    env: str | None = None
    url: str | None = None
    team: str | None = None
    deployments: list[NextDataDeployment]


class GithubDeploy(_Model):
    env: str
    at: str
    outcome: Literal["success", "failure", "error", "pending"]


class GithubSummary(_Model):
    repo: str
    url: str | None = None
    lastProdDeploy: str | None = None
    prodDeploys30d: int
    deploys30d: int
    failed30d: int
    reached: str | None = None
    failingNow: list[str]
    recent: list[GithubDeploy]
    weekly: list[int]
    weeklyByStep: dict[str, list[int]] | None = None
    weeklySucceededOther: list[int] | None = None
    classification: dict[str, str] | None = None


class DeliveryEnv(_Model):
    id: str
    label: str
    prod: bool
    path: bool
    repos: int
    deploys30d: int
    failed30d: int


class DeliveryTotals(_Model):
    repos: int
    active30d: int
    deploys30d: int
    failed30d: int
    prodAttempts30d: int
    prodFailed30d: int
    reachedProd: int
    notInRegister: int
    lastProdDeploy: str | None = None
    lastProdRepo: str | None = None
    brokenNow: int
    pathEnvs: int
    bypass30d: int
    prodCommits30d: int
    recoveryHours30d: float | None = None
    recoverySamples: int
    onboarded: int
    succeeded30d: int


class DeliveryWeek(_Model):
    week: str
    start: str
    deploys: int
    failed: int
    prodSuccess: int
    firstDeploys: int
    succeeded: int
    byStep: dict[str, int] | None = None
    succeededOther: int | None = None


class DeliveryTeam(_Model):
    team: str
    label: str
    repos: int
    deploys30d: int
    failed30d: int
    reachedProd: int
    succeeded30d: int
    reached: dict[str, int]


class RepoEnv(_Model):
    env: str
    lastSuccess: str | None = None
    deploys30d: int
    failed30d: int


DomainSource = Literal["crosswalk", "register", "onboarding request", "product-domains.yaml", "name rule", "team", "default"]  # onboarding request: 2026-11-23


class DeliveryRepo(_Model):
    name: str
    url: str | None = None
    team: str | None = None
    domain: str
    domainSource: DomainSource
    urn: str | None = None
    excluded: str | None = None
    envs: list[RepoEnv]
    lastDeploy: str | None = None
    lastFailure: str | None = None
    lastProdDeploy: str | None = None
    prodDeploys: int
    deploys30d: int
    failed30d: int
    weekly: list[int]
    reached: str | None = None
    failingNow: list[str]
    classification: dict[str, str] | None = None


class DeliveryBroken(_Model):
    repo: str
    urn: str | None = None
    env: str
    since: str
    lastSuccess: str | None = None


class DeliveryBypass(_Model):
    repo: str
    urn: str | None = None
    sha: str
    at: str


class DeliveryMilestone(_Model):
    repo: str
    urn: str | None = None
    env: str
    at: str


class ClassificationCode(_Model):
    code: str
    label: str
    definition: str


class ClassificationKind(_Model):
    kind: str
    label: str
    codes: list[ClassificationCode]


class DeliveryScope(_Model):
    totals: DeliveryTotals
    envs: list[DeliveryEnv]
    weekly: list[DeliveryWeek]
    teams: list[DeliveryTeam]


class Delivery(_Model):
    fetchedAt: str
    org: str | None = None
    windowDays: int
    envs: list[DeliveryEnv]
    totals: DeliveryTotals
    weekly: list[DeliveryWeek]
    teams: list[DeliveryTeam]
    repos: list[DeliveryRepo]
    broken: list[DeliveryBroken]
    bypass: list[DeliveryBypass]
    milestones: list[DeliveryMilestone]
    classification: list[ClassificationKind] | None = None
    byDomain: dict[str, DeliveryScope] | None = None


class ReportingItem(_Model):
    kind: CoverageKind
    scope: str
    have: int
    of: int
    missing: list[str]


class ProductFlag(_Model):
    code: Literal["OVERDUE", "SLIPPING", "NO_DPO", "NOT_UPDATED", "UNUSED", "PENDING_URN"]
    reason: str


Stage = Literal["Inception", "Discovery", "Design/Develop", "Test/Launch", "Operate/Support", "Retire"]
Lifecycle = Literal["Ideation", "In design", "In development", "In testing", "Live", "Failed / retired"]
Status = Literal["In design", "In build", "In certification", "Live", "Live · in revision", "Retired", "Cancelled"]


class ProductRow(_Model):
    urn: str
    name: str
    domain: str
    dpo: str | None = None
    dpoSource: Literal["register", "nextdata", "spec", "default"] | None = None
    ownerStatus: Literal["declared", "default", "missing", "not_confirmed"] | None = None
    stage: Stage
    status: Status
    lifecycle: Lifecycle
    signal: Literal["red", "orange", "yellow", "green", "grey", "unreported"]
    iteration: int
    gates: list[GateRecord]
    lastGate: GateRecord | None = None
    firstG4Date: str | None = None
    daysInStage: int
    nextGate: PlannedGate | None = None
    plannedGA: PlannedGA | None = None
    inputProducts: list[str]
    consumedByProducts: list[str]
    namedConsumers: int
    activeUsers30d: SourcedNumber | None = None
    firstConsumerDate: SourcedDate | None = None
    validation: ValidationSummary | None = None
    nextdata: NextDataSummary | None = None
    platformDomain: str | None = None
    github: GithubSummary | None = None
    flags: list[ProductFlag]
    dpoComment: str | None = None
    reviewedOn: str | None = None
    cancelledOn: str | None = None


class TrendPoint(_Model):
    quarter: str
    domain: str
    certified: int
    target: int | None


class HealthItem(_Model):
    quarter: str
    scope: str
    # The pipeline writes three open-quarter states (ADR-003 revision 2026-11-23). The schema also accepts the legacy
    # "ahead" so approved snapshots written before then still validate; it reads as on-track with ahead = true.
    status: Literal["on-track", "at-risk", "off-track", "above-target", "met-target", "below-target", "no-target"]
    certified: int
    target: int | None
    expected: int | None
    pace: Number | None
    elapsed: Number
    forecast: int
    late: int
    lateUrns: list[str]
    ahead: bool | None = None


class WeeklyPoint(_Model):
    quarter: str
    week: str
    end: str
    certified: int
    byDomain: dict[str, int]


class QuarterProduct(_Model):
    urn: str
    lifecycle: Lifecycle
    status: Status
    lastGate: GateRecord | None = None
    firstG4Date: str | None = None


class QuarterView(_Model):
    quarter: str
    asOfDate: str
    metrics: list[MetricValue]
    products: list[QuarterProduct]


class DataQualityItem(_Model):
    severity: Literal["blocker", "warning", "info"]
    rule: str
    message: str
    urn: str | None = None
    file: str | None = None
    row: int | None = None


class LinkPath(_Model):
    from_: str | None = Field(default=None, alias="from")
    to: str | None = None


class Link(_Model):
    from_: str = Field(alias="from")
    to: str
    port: str | None = None
    source: Literal["spec", "grant", "register"]
    crossDomain: bool | None
    fromDomain: str | None = None
    toDomain: str | None = None
    onPath: LinkPath | None = None


class Grant(_Model):
    team: str
    product: str
    port: str
    environments: list[str]


class Snapshot(_Model):
    schemaVersion: Literal["1.0"]
    weekId: str
    asOfDate: str
    quarter: str
    generatedAt: str
    signOff: SignOff
    notice: str | None = None
    domains: list[DomainInfo]
    sources: list[SourceInfo]
    registry: RegistryInfo
    metrics: list[MetricValue]
    products: list[ProductRow]
    trend: list[TrendPoint]
    changes: list[str]
    dataQuality: list[DataQualityItem]
    reporting: list[ReportingItem] | None = None
    health: list[HealthItem] | None = None
    weekly: list[WeeklyPoint] | None = None
    quarters: list[QuarterView] | None = None
    delivery: Delivery | None = None
    links: list[Link] | None = None
    grants: list[Grant] | None = None


# Fields that stay in the JSON even when null (required + nullable in the schema).
NULLABLE_REQUIRED = {MetricValue: ("value",), TrendPoint: ("target",), HealthItem: ("pace", "expected", "target"), Link: ("crossDomain",)}  # tuples: a fixed key order in the JSON
