import assert from "node:assert/strict";
import test from "node:test";

import { decodeDeskConfig } from "@/lib/desk-config";
import { vaultExistsFor } from "@/types/desk";

test("rejects a non-object desk configuration response", () => {
  assert.equal(decodeDeskConfig(null), null);
  assert.equal(decodeDeskConfig([]), null);
});

test("uses safe display defaults for a valid minimal desk response", () => {
  const config = decodeDeskConfig({ workspacePath: "/repo" });

  assert.equal(config?.workspacePath, "/repo");
  assert.equal(config?.displayName, "(unknown)");
  assert.equal(config?.vaultSetup, "missing");
  assert.equal(config?.acpxPermissionMode, "approve-reads");
});

test("rejects invalid typed values instead of placing them in component state", () => {
  assert.equal(decodeDeskConfig({ workspacePath: 7 }), null);
  assert.equal(
    decodeDeskConfig({
      workspacePath: "/repo",
      preflight: {
        skills: { status: "ready", pluginRoot: "/plugin", names: [7] },
      },
    }),
    null,
  );
});

test("decodes the skills discovery union", () => {
  const ready = decodeDeskConfig({
    workspacePath: "/repo",
    preflight: {
      skills: { status: "ready", pluginRoot: "/plugin", names: ["wiki-setup"] },
    },
  });
  assert.deepEqual(ready?.preflight.skills, {
    status: "ready",
    pluginRoot: "/plugin",
    names: ["wiki-setup"],
  });

  const unavailable = decodeDeskConfig({
    workspacePath: "/repo",
    preflight: { skills: { status: "unavailable" } },
  });
  assert.deepEqual(unavailable?.preflight.skills, {
    status: "unavailable",
    pluginRoot: null,
  });
});

test("rejects a ready skills state without a plugin root", () => {
  assert.equal(
    decodeDeskConfig({
      workspacePath: "/repo",
      preflight: { skills: { status: "ready", names: ["wiki-setup"] } },
    }),
    null,
  );
  assert.equal(
    decodeDeskConfig({
      workspacePath: "/repo",
      preflight: { skills: { status: "ready", pluginRoot: null, names: [] } },
    }),
    null,
  );
});

test("rejects an unknown skills status instead of guessing", () => {
  assert.equal(
    decodeDeskConfig({
      workspacePath: "/repo",
      preflight: { skills: { status: "maybe", pluginRoot: "/plugin" } },
    }),
    null,
  );
});

test("decodes the chat gate and rejects values outside it", () => {
  const skipped = decodeDeskConfig({
    workspacePath: "/repo",
    preflight: { chatGate: "allowed_skipped_check" },
  });
  assert.equal(skipped?.preflight.chatGate, "allowed_skipped_check");

  assert.equal(
    decodeDeskConfig({ workspacePath: "/repo" })?.preflight.chatGate,
    "blocked",
  );
  assert.equal(
    decodeDeskConfig({
      workspacePath: "/repo",
      preflight: { chatGate: "maybe" },
    }),
    null,
  );
});

test("derives vault existence from the setup state instead of a second flag", () => {
  const missing = decodeDeskConfig({
    workspacePath: "/repo",
    vaultSetup: "missing",
  });
  const ready = decodeDeskConfig({
    workspacePath: "/repo",
    vaultSetup: "ready",
  });

  assert.ok(missing);
  assert.ok(ready);
  assert.equal(vaultExistsFor(missing.vaultSetup), false);
  assert.equal(vaultExistsFor(ready.vaultSetup), true);
  assert.equal(vaultExistsFor("no_config"), true);
});
