#!/usr/bin/env bun
/** Entrypoint do binário de native messaging (anota-native.exe). */
import { runNativeHost } from "../native/host";
import { openReady } from "../runtime";

const db = openReady();
runNativeHost(db);
