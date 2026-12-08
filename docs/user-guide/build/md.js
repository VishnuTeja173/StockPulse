// Markdown (GitHub-flavoured) -> HTML on stdout. Usage: node md.js file.md
const fs = require("fs")
const { marked } = require("marked")
process.stdout.write(marked.parse(fs.readFileSync(process.argv[2], "utf8"), { gfm: true }))
