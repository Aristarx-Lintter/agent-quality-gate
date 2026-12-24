//! Type-safe guard decisions and fail-closed client capability degradation.

/// Policy decision outcome without an attached reason.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DecisionKind {
    Allow,
    Ask,
    ForceAsk,
    Deny,
}

impl DecisionKind {
    /// Returns the wire-protocol string representation.
    #[must_use]
    pub const fn as_str(self) -> &'static str {
        match self {
            Self::Allow => "allow",
            Self::Ask => "ask",
            Self::ForceAsk => "force_ask",
            Self::Deny => "deny",
        }
    }

    /// Returns `true` only when the decision permits the operation without interruption.
    #[must_use]
    pub const fn is_allow(self) -> bool {
        matches!(self, Self::Allow)
    }

    /// Degrades this decision to match the client's supported protocol surface.
    ///
    /// Invariant: `Ask`, `ForceAsk`, and `Deny` never degrade to `Allow`.
    #[must_use]
    pub const fn degrade_for(self, caps: ClientCapabilities) -> Self {
        match self {
            Self::Allow => Self::Allow,
            Self::Deny => Self::Deny,
            Self::ForceAsk => match caps {
                ClientCapabilities::Full => Self::ForceAsk,
                ClientCapabilities::AskOnly => Self::Ask,
                ClientCapabilities::DenyOnly => Self::Deny,
            },
            Self::Ask => match caps {
                ClientCapabilities::Full | ClientCapabilities::AskOnly => Self::Ask,
                ClientCapabilities::DenyOnly => Self::Deny,
            },
        }
    }
}

/// Interactive confirmation capabilities supported by a hook client.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ClientCapabilities {
    /// Client cannot prompt interactively; any non-allow decision must become `deny`.
    DenyOnly,
    /// Client supports `allow`, `ask`, and `deny`, but not `force_ask`.
    AskOnly,
    /// Client supports `allow`, `ask`, `force_ask`, and `deny`.
    Full,
}

/// Supported hook client protocols.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Client {
    Agy,
    Claude,
    OpenCode,
}

impl Client {
    /// Parses a CLI `--client` identifier.
    #[must_use]
    pub fn parse(value: &str) -> Option<Self> {
        match value {
            "agy" => Some(Self::Agy),
            "claude" => Some(Self::Claude),
            "opencode" => Some(Self::OpenCode),
            _ => None,
        }
    }

    /// Returns the interactive confirmation capabilities of this client.
    #[must_use]
    pub const fn capabilities(self) -> ClientCapabilities {
        match self {
            Self::Agy => ClientCapabilities::Full,
            Self::Claude => ClientCapabilities::AskOnly,
            Self::OpenCode => ClientCapabilities::DenyOnly,
        }
    }
}

/// Policy decision paired with an optional human-readable reason.
///
/// Constructors guarantee that non-`Allow` decisions always carry a non-empty reason.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Decision {
    kind: DecisionKind,
    reason: Option<String>,
}

impl Decision {
    /// Permits the operation without interruption.
    #[must_use]
    pub const fn allow() -> Self {
        Self {
            kind: DecisionKind::Allow,
            reason: None,
        }
    }

    /// Requests user confirmation before proceeding.
    #[must_use]
    pub fn ask(reason: impl Into<String>) -> Self {
        Self::with_reason(DecisionKind::Ask, reason, "confirmation required by policy")
    }

    /// Requests mandatory user confirmation before proceeding.
    #[must_use]
    pub fn force_ask(reason: impl Into<String>) -> Self {
        Self::with_reason(
            DecisionKind::ForceAsk,
            reason,
            "explicit confirmation required by policy",
        )
    }

    /// Rejects the operation outright.
    #[must_use]
    pub fn deny(reason: impl Into<String>) -> Self {
        Self::with_reason(DecisionKind::Deny, reason, "denied by policy (fail-closed)")
    }

    /// Returns the decision kind.
    #[must_use]
    pub const fn kind(&self) -> DecisionKind {
        self.kind
    }

    /// Returns the attached reason, if present.
    #[must_use]
    pub fn reason(&self) -> Option<&str> {
        self.reason.as_deref()
    }

    /// Returns `true` only when the decision is `Allow`.
    #[must_use]
    pub const fn is_allow(&self) -> bool {
        self.kind.is_allow()
    }

    /// Degrades this decision for the given client capabilities while preserving its reason.
    ///
    /// Invariant: `Ask`, `ForceAsk`, and `Deny` never degrade to `Allow`, and non-`Allow`
    /// results preserve the non-empty reason established at construction.
    #[must_use]
    pub fn degrade_for(&self, caps: ClientCapabilities) -> Self {
        let degraded = self.kind.degrade_for(caps);
        if degraded.is_allow() {
            Self::allow()
        } else {
            Self {
                kind: degraded,
                reason: self.reason.clone(),
            }
        }
    }

    fn with_reason(kind: DecisionKind, reason: impl Into<String>, fallback: &str) -> Self {
        let raw = reason.into();
        let normalized = if raw.trim().is_empty() {
            fallback.to_owned()
        } else {
            raw
        };
        Self {
            kind,
            reason: Some(normalized),
        }
    }
}
