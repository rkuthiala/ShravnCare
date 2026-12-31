/**
 * Deterministic OpenAPI -> TypeScript contract generator.
 * Reads ../api/openapi.json and writes src/api/generated.ts.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const openapiPath = path.resolve(__dirname, "../../api/openapi.json");
const outPath = path.resolve(__dirname, "../src/api/generated.ts");

const spec = JSON.parse(fs.readFileSync(openapiPath, "utf8"));
const paths = spec.paths ?? {};
const schemas = spec.components?.schemas ?? {};

function tsType(schema) {
  if (!schema) return "unknown";
  if (schema.$ref) {
    return schema.$ref.split("/").pop();
  }
  if (schema.anyOf) {
    return schema.anyOf.map((s) => (s.type === "null" ? "null" : tsType(s))).join(" | ");
  }
  if (schema.enum) {
    return schema.enum.map((v) => JSON.stringify(v)).join(" | ");
  }
  switch (schema.type) {
    case "string":
      return "string";
    case "integer":
    case "number":
      return "number";
    case "boolean":
      return "boolean";
    case "array":
      return `Array<${tsType(schema.items)}>`;
    case "object": {
      if (schema.additionalProperties && typeof schema.additionalProperties === "object") {
        return `Record<string, ${tsType(schema.additionalProperties)}>`;
      }
      return "Record<string, unknown>";
    }
    default:
      return "unknown";
  }
}

const lines = [
  "/* eslint-disable */",
  "/** AUTO-GENERATED from apps/api/openapi.json — do not edit by hand. */",
  "",
  `export const OPENAPI_TITLE = ${JSON.stringify(spec.info?.title ?? "AarogyaVahan API")} as const;`,
  `export const OPENAPI_VERSION = ${JSON.stringify(spec.info?.version ?? "0.1.0")} as const;`,
  "",
];

for (const [name, schema] of Object.entries(schemas)) {
  if (schema.enum) {
    lines.push(`export type ${name} = ${tsType(schema)};`);
    lines.push("");
    continue;
  }
  const props = schema.properties ?? {};
  const required = new Set(schema.required ?? []);
  lines.push(`export interface ${name} {`);
  for (const [propName, propSchema] of Object.entries(props)) {
    const opt = required.has(propName) ? "" : "?";
    lines.push(`  ${propName}${opt}: ${tsType(propSchema)};`);
  }
  lines.push("}");
  lines.push("");
}

lines.push("export const API_PATHS = {");
for (const [p, ops] of Object.entries(paths)) {
  const methods = Object.keys(ops).filter((m) =>
    ["get", "post", "put", "patch", "delete"].includes(m)
  );
  lines.push(`  ${JSON.stringify(p)}: ${JSON.stringify(methods)},`);
}
lines.push("} as const;");
lines.push("");
lines.push("export type ApiPath = keyof typeof API_PATHS;");
lines.push("");

fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, lines.join("\n"), "utf8");
console.log(
  `Generated ${path.relative(process.cwd(), outPath)} (${Object.keys(schemas).length} schemas, ${Object.keys(paths).length} paths)`
);
