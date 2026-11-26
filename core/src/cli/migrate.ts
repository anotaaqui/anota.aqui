import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { migrate, openDb, type Migration } from "../db";
import { BUNDLED_MIGRATIONS } from "../migrations.bundled";

const MIGRATIONS: Migration[] = BUNDLED_MIGRATIONS;

const target = process.argv[2] ?? "data/anota.sqlite";
const absolute = resolve(target);

mkdirSync(dirname(absolute), { recursive: true });

const db = openDb(absolute);
const applied = migrate(db, MIGRATIONS);
const themes = db.query("SELECT COUNT(*) AS n FROM themes").get() as { n: number };
const version = db.query("SELECT MAX(version) AS v FROM schema_migrations").get() as { v: number | null };

console.log(
  JSON.stringify(
    {
      db: absolute,
      applied,
      schema_version: version.v,
      themes: themes.n,
    },
    null,
    2,
  ),
);

db.close();
