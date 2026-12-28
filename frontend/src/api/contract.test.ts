import { describe, expect, test } from "vitest";

import { contract, dataSchema, findMismatch, type Schema } from "./contract";

const FRESHNESS: Schema = { $ref: "#/components/schemas/Freshness" };
const freshness = {
  status: "outdated",
  reasons: ["missing_results"],
  latest_result_at: "2026-01-02T15:00:00Z",
  missing_results: 3,
  imports: [{ provider: "invented", last_import_at: "2026-01-03T10:00:00.5Z" }],
};

describe("findMismatch, with a real schema of the contract", () => {
  test.each([
    ["a complete answer", freshness],
    ["null where it is allowed", { ...freshness, latest_result_at: null }],
    ["an empty list", { ...freshness, reasons: [], imports: [] }],
    ["zero", { ...freshness, missing_results: 0 }],
    ["a property that the contract does not know", { ...freshness, added_later: 1 }],
  ])("accepts %s", (_name, value) => {
    expect(findMismatch(value, FRESHNESS)).toBeNull();
  });

  test.each([
    ["undefined", undefined, "answer"],
    ["null", null, "answer"],
    ["a list", [], "answer"],
    ["a text", "outdated", "answer"],
    ["an unknown value", { ...freshness, status: "stale" }, "answer.status"],
    ["an unknown value in a list", { ...freshness, reasons: ["x"] }, "answer.reasons[0]"],
    ["a number as text", { ...freshness, missing_results: "3" }, "answer.missing_results"],
    ["a fraction", { ...freshness, missing_results: 2.5 }, "answer.missing_results"],
    ["null", { ...freshness, missing_results: null }, "answer.missing_results"],
    ["an impossible date", { ...freshness, latest_result_at: "soon" }, "answer.latest_result_at"],
    ["an object as a list", { ...freshness, imports: {} }, "answer.imports"],
    [
      "a wrong item after a good one",
      { ...freshness, reasons: ["missing_results", "x"] },
      "answer.reasons[1]",
    ],
    [
      "a missing field in a list",
      { ...freshness, imports: [{ provider: "invented" }] },
      "answer.imports[0].last_import_at",
    ],
  ])("refuses %s and says where", (_name, value, place) => {
    expect(findMismatch(value, FRESHNESS)).toBe(place);
  });

  test.each(Object.keys(freshness))("refuses an answer without %s", (name) => {
    const { [name]: _removed, ...rest } = freshness as Record<string, unknown>;
    expect(findMismatch(rest, FRESHNESS)).toBe(`answer.${name}`);
  });
});

describe("findMismatch, with small schemas", () => {
  test("checks the values of an object with free names", () => {
    const schema: Schema = { type: "object", additionalProperties: { type: "integer" } };
    expect(findMismatch({ a: 1, b: 2 }, schema)).toBeNull();
    expect(findMismatch({ a: 1, b: "2" }, schema)).toBe("answer.b");
  });

  test("checks constants and booleans", () => {
    expect(findMismatch("x", { type: "string", const: "x" })).toBeNull();
    expect(findMismatch("y", { type: "string", const: "x" })).toBe("answer");
    expect(findMismatch(false, { type: "boolean" })).toBeNull();
    expect(findMismatch(0, { type: "boolean" })).toBe("answer");
  });

  test("names the deepest place when no option matches", () => {
    const schema: Schema = { anyOf: [FRESHNESS, { type: "null" }] };
    expect(findMismatch({ ...freshness, status: "stale" }, schema)).toBe("answer.status");
  });

  test("refuses what it cannot check", () => {
    expect(findMismatch(1, { $ref: "#/components/schemas/Missing" })).toBe("answer");
    expect(findMismatch(1, { type: "tuple" })).toBe("answer");
  });
});

describe("the contract", () => {
  const readable = Object.keys(contract.paths).filter((path) => contract.paths[path]?.get);

  test.each(readable)("%s has data for the status 200", (path) => {
    expect(dataSchema(path, 200)).toBeDefined();
  });

  test("the status 503 means data only for /health", () => {
    const withData = readable.filter((path) => dataSchema(path, 503));
    expect(withData).toEqual(["/api/v1/health"]);
  });

  test("an unknown path or status has no data", () => {
    expect(dataSchema("/api/v1/unknown", 200)).toBeUndefined();
    expect(dataSchema("/api/v1/leagues", 204)).toBeUndefined();
  });

  test("the answers use only rules that findMismatch knows", () => {
    // Rules in the first line are checked; the others only describe, and change nothing.
    const checked = "$ref type format enum const anyOf items properties required additionalProperties";
    const descriptive = "title description default";
    const known = new Set(`${checked} ${descriptive}`.split(" "));
    const unknown = new Set<string>();
    const visited = new Set<Schema>();

    function visit(schema: Schema | undefined) {
      if (!schema || visited.has(schema)) return;
      visited.add(schema);
      for (const rule of Object.keys(schema)) if (!known.has(rule)) unknown.add(rule);
      if (schema.$ref) visit(contract.components.schemas[schema.$ref.split("/").at(-1)!]);
      if (typeof schema.additionalProperties === "object") visit(schema.additionalProperties);
      for (const part of [schema.items, ...(schema.anyOf ?? [])]) visit(part);
      for (const part of Object.values(schema.properties ?? {})) visit(part);
    }
    for (const path of readable) {
      for (const response of Object.values(contract.paths[path]!.get!.responses)) {
        visit(response.content?.["application/json"]?.schema);
      }
    }

    expect([...unknown]).toEqual([]);
    expect(visited.size).toBeGreaterThan(100);
  });
});
