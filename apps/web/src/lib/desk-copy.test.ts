import assert from "node:assert/strict";
import test from "node:test";

import {
  skillCountLabel,
  skillsSourceLabel,
  vaultSetupLabel,
} from "./desk-copy";

test("vault setup states read as sentences, not enum values", () => {
  assert.equal(vaultSetupLabel("no_config"), "Vault found, not configured yet");
  assert.equal(vaultSetupLabel("ready"), "Ready");
  assert.doesNotMatch(vaultSetupLabel("incomplete"), /_|incomplete/);
});

test("skills source is described in words and absent when unknown", () => {
  assert.equal(skillsSourceLabel(null), null);
  assert.match(skillsSourceLabel("walk") ?? "", /workspace/);
  assert.match(skillsSourceLabel("env") ?? "", /LLM_WIKI_PLUGIN_ROOT/);
});

test("skill count pluralises", () => {
  assert.equal(skillCountLabel(1), "1 skill loaded");
  assert.equal(skillCountLabel(33), "33 skills loaded");
});
