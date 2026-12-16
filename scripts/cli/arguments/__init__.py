"""Validated value objects for argparse command boundaries.

``argparse.Namespace`` exposes every attribute as ``Any``. Command-specific
value objects make the small, stable argument contracts explicit before values
reach domain code.
"""

from __future__ import annotations

from cli.arguments.choices import (
    BENCHMARK_COMMANDS as BENCHMARK_COMMANDS,
)
from cli.arguments.choices import (
    GIT_COMMANDS as GIT_COMMANDS,
)
from cli.arguments.choices import (
    GRAPH_MODES as GRAPH_MODES,
)
from cli.arguments.choices import (
    INTEGRATIONS_COMMANDS as INTEGRATIONS_COMMANDS,
)
from cli.arguments.choices import (
    KNOWLEDGE_GRAPH_COMMANDS as KNOWLEDGE_GRAPH_COMMANDS,
)
from cli.arguments.choices import (
    MEMORY_COMMANDS as MEMORY_COMMANDS,
)
from cli.arguments.choices import (
    METRICS_COMMANDS as METRICS_COMMANDS,
)
from cli.arguments.choices import (
    RAW_ACTIONS as RAW_ACTIONS,
)
from cli.arguments.choices import (
    SEARCH_SCOPES as SEARCH_SCOPES,
)
from cli.arguments.choices import (
    BenchmarkCommand as BenchmarkCommand,
)
from cli.arguments.choices import (
    GitCommand as GitCommand,
)
from cli.arguments.choices import (
    GraphMode as GraphMode,
)
from cli.arguments.choices import (
    IntegrationsCommand as IntegrationsCommand,
)
from cli.arguments.choices import (
    KnowledgeGraphCommand as KnowledgeGraphCommand,
)
from cli.arguments.choices import (
    MemoryCommand as MemoryCommand,
)
from cli.arguments.choices import (
    MetricsCommand as MetricsCommand,
)
from cli.arguments.choices import (
    RawAction as RawAction,
)
from cli.arguments.choices import (
    SearchScope as SearchScope,
)
from cli.arguments.converters import (
    MAX_PORT as MAX_PORT,
)
from cli.arguments.converters import (
    boolean as boolean,
)
from cli.arguments.converters import (
    nonnegative_int as nonnegative_int,
)
from cli.arguments.converters import (
    port_number as port_number,
)
from cli.arguments.converters import (
    positive_int as positive_int,
)
from cli.arguments.git import (
    GitArgs as GitArgs,
)
from cli.arguments.knowledge import (
    KnowledgeGraphArgs as KnowledgeGraphArgs,
)
from cli.arguments.knowledge import (
    MemoryArgs as MemoryArgs,
)
from cli.arguments.metrics import (
    BenchmarkArgs as BenchmarkArgs,
)
from cli.arguments.metrics import (
    MetricsArgs as MetricsArgs,
)
from cli.arguments.quality import (
    CompileArgs as CompileArgs,
)
from cli.arguments.quality import (
    DiffArgs as DiffArgs,
)
from cli.arguments.quality import (
    KnowledgeTestArgs as KnowledgeTestArgs,
)
from cli.arguments.quality import (
    LintArgs as LintArgs,
)
from cli.arguments.quality import (
    ValidateArgs as ValidateArgs,
)
from cli.arguments.raw import (
    RawFinishArgs as RawFinishArgs,
)
from cli.arguments.raw import (
    RawRecordArgs as RawRecordArgs,
)
from cli.arguments.raw import (
    RawValidateArgs as RawValidateArgs,
)
from cli.arguments.readers import (
    required_text as required_text,
)
from cli.arguments.site import (
    BuildSiteArgs as BuildSiteArgs,
)
from cli.arguments.site import (
    GraphArgs as GraphArgs,
)
from cli.arguments.sources import (
    IngestArgs as IngestArgs,
)
from cli.arguments.sources import (
    IntegrationsArgs as IntegrationsArgs,
)
from cli.arguments.sources import (
    ResearchLoopArgs as ResearchLoopArgs,
)
from cli.arguments.sources import (
    SearchArgs as SearchArgs,
)
from cli.arguments.sources import (
    SecurityArgs as SecurityArgs,
)
from cli.arguments.vault import (
    ConfigureArgs as ConfigureArgs,
)
from cli.arguments.vault import (
    SetupArgs as SetupArgs,
)
from cli.arguments.vault import (
    TeardownArgs as TeardownArgs,
)
from cli.arguments.vault import (
    VaultArgs as VaultArgs,
)
from cli.arguments.vault import (
    WakeupArgs as WakeupArgs,
)
