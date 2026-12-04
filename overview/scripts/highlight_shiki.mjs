#!/usr/bin/env node

import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";

function parseArgs(argv) {
    let root = null;
    for (let index = 0; index < argv.length; index += 1) {
        if (argv[index] === "--root") {
            root = argv[index + 1] || null;
            index += 1;
        }
    }
    if (!root) {
        throw new Error("--root is required");
    }
    return { root: path.resolve(root) };
}

async function loadShiki(scriptDir, root) {
    for (const base of [scriptDir, root]) {
        try {
            const requireFrom = createRequire(path.join(base, "resolve-overview.cjs"));
            const resolved = requireFrom.resolve("shiki");
            return await import(pathToFileURL(resolved).href);
        } catch {}
    }
    return await import("shiki");
}

function languageResolver(shiki) {
    const bundled = shiki.bundledLanguages || {};
    const aliases = new Map();
    for (const info of shiki.bundledLanguagesInfo || []) {
        aliases.set(info.id, info.id);
        for (const alias of info.aliases || []) {
            aliases.set(alias, info.id);
        }
    }
    return (language) => {
        if (typeof language !== "string" || !language) {
            return "text";
        }
        const lower = language.toLowerCase();
        if (Object.hasOwn(bundled, lower)) {
            return lower;
        }
        if (aliases.has(lower)) {
            return aliases.get(lower);
        }
        if (Object.hasOwn(bundled, language)) {
            return language;
        }
        if (aliases.has(language)) {
            return aliases.get(language);
        }
        return "text";
    };
}

async function readInput() {
    const chunks = [];
    for await (const chunk of process.stdin) {
        chunks.push(chunk);
    }
    const text = Buffer.concat(chunks).toString("utf8");
    if (!text.trim()) {
        throw new Error("expected JSON on stdin");
    }
    const parsed = JSON.parse(text);
    if (!parsed || !Array.isArray(parsed.items)) {
        throw new Error("expected an items array");
    }
    return parsed.items;
}

function stripTrailingNewline(code) {
    return String(code ?? "").replace(/\r?\n$/, "");
}

function innerCode(html) {
    const match = html.match(/<code\b[^>]*>([\s\S]*?)<\/code>/);
    if (!match) {
        throw new Error("Shiki output did not contain a code element");
    }
    return match[1].replace(/<\/span>\r?\n<span class="line">/g, '</span><span class="line">');
}

async function main() {
    const { root } = parseArgs(process.argv.slice(2));
    const items = await readInput();
    if (!items.length) {
        process.stdout.write(JSON.stringify({ results: {} }) + "\n");
        return;
    }

    const scriptDir = path.dirname(fileURLToPath(import.meta.url));
    const shiki = await loadShiki(scriptDir, root);
    const resolveLanguage = languageResolver(shiki);
    const languages = [...new Set(items.map((item) => resolveLanguage(item.lang)))];
    const highlighter = await shiki.createHighlighter({
        themes: ["github-light", "github-dark"],
        langs: languages,
    });
    const results = {};
    for (const item of items) {
        if (!item || typeof item.id !== "string") {
            throw new Error("every item needs a string id");
        }
        const html = highlighter.codeToHtml(stripTrailingNewline(item.code), {
            lang: resolveLanguage(item.lang),
            themes: {
                light: "github-light",
                dark: "github-dark",
            },
            defaultColor: "light",
        });
        results[item.id] = innerCode(html);
    }
    highlighter.dispose?.();
    process.stdout.write(JSON.stringify({ results }) + "\n");
}

main().catch((error) => {
    process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
    process.exit(1);
});
