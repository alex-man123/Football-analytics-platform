/**
 * Checks at run time that an answer has the form promised by the API contract.
 *
 * TypeScript trusts the types and cannot see what really arrives. The rules come from
 * openapi.json, the same file as the types, so they are never written twice.
 */
import openapi from "../../openapi.json";

/** The part of JSON Schema used by the answers of the API. A test finds anything else. */
export interface Schema {
  $ref?: string;
  type?: string;
  format?: string;
  enum?: unknown[];
  const?: unknown;
  anyOf?: Schema[];
  items?: Schema;
  properties?: Record<string, Schema>;
  required?: string[];
  additionalProperties?: boolean | Schema;
}

interface Operation {
  responses: Record<string, { content?: { "application/json"?: { schema: Schema } } }>;
}

export interface Contract {
  paths: Record<string, { get?: Operation }>;
  components: { schemas: Record<string, Schema> };
}

const REFERENCE = "#/components/schemas/";
export const ERROR_SCHEMA: Schema = { $ref: `${REFERENCE}ErrorResponse` };

export const contract = openapi as unknown as Contract;

/**
 * The form of the data for this status. Undefined when the status means an error.
 *
 * /health answers 503 with data, not with an error: the API runs, but the database does not.
 */
export function dataSchema(path: string, status: number): Schema | undefined {
  const response = contract.paths[path]?.get?.responses[status];
  const schema = response?.content?.["application/json"]?.schema;
  return schema?.$ref === ERROR_SCHEMA.$ref ? undefined : schema;
}

/** The first place where the value differs from the schema, or null when it matches. */
export function findMismatch(value: unknown, schema: Schema, place = "answer"): string | null {
  if (schema.$ref) {
    const target = contract.components.schemas[schema.$ref.slice(REFERENCE.length)];
    return target ? findMismatch(value, target, place) : place;
  }
  if (schema.anyOf) {
    const mismatches = schema.anyOf.map((option) => findMismatch(value, option, place));
    if (mismatches.includes(null)) return null;
    // The deepest place says more than "none of the options".
    return mismatches.reduce((a, b) => (b!.length > a!.length ? b : a), place);
  }
  if (schema.enum && !schema.enum.includes(value)) return place;
  if ("const" in schema && value !== schema.const) return place;

  switch (schema.type) {
    case undefined:
      return null;
    case "null":
      return value === null ? null : place;
    case "boolean":
    case "number":
      return typeof value === schema.type ? null : place;
    case "integer":
      return Number.isInteger(value) ? null : place;
    case "string":
      return typeof value === "string" && isDateIfNeeded(value, schema.format) ? null : place;
    case "array":
      return Array.isArray(value) ? findItemMismatch(value, schema, place) : place;
    case "object":
      return isObject(value) ? findPropertyMismatch(value, schema, place) : place;
    default:
      return place;
  }
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isDateIfNeeded(value: string, format: string | undefined): boolean {
  return !format?.startsWith("date") || !Number.isNaN(Date.parse(value));
}

function findItemMismatch(items: unknown[], schema: Schema, place: string): string | null {
  if (!schema.items) return null;
  for (const [index, item] of items.entries()) {
    const mismatch = findMismatch(item, schema.items, `${place}[${index}]`);
    if (mismatch) return mismatch;
  }
  return null;
}

function findPropertyMismatch(
  value: Record<string, unknown>,
  schema: Schema,
  place: string,
): string | null {
  const missing = schema.required?.find((name) => !Object.hasOwn(value, name));
  if (missing !== undefined) return `${place}.${missing}`;

  for (const [name, item] of Object.entries(value)) {
    // A property that the contract does not know is allowed: nothing here uses it.
    const known = schema.properties && Object.hasOwn(schema.properties, name);
    const itemSchema = known ? schema.properties![name] : schema.additionalProperties;
    if (typeof itemSchema !== "object") continue;
    const mismatch = findMismatch(item, itemSchema, `${place}.${name}`);
    if (mismatch) return mismatch;
  }
  return null;
}
