# TrendLens plugin for Claude Code

Ask Claude Code about tech news from the last 30 days and get short answers with links.

## Install
In Claude Code:

```
/plugin marketplace add rmadil9/trendlens
/plugin install trendlens@trendlens
```

No account or API key is needed.

## Use
```
/trendlens:brief AI chips week
```

Or just ask: "What is new with Nvidia this week?"

## What it adds
- **An MCP server** at `https://trendlens.adil9.tech/mcp` with three read-only tools:
  `search_news`, `get_article` and `list_sources`.
- **A skill**, `brief`, that searches, checks the articles and writes a brief with sources.

## Good to know
- Your search words are sent to the TrendLens server, which passes them to Google's embedding
  API. Nothing else from your session is sent.
- Sources: Ars Technica, TechCrunch, The Verge, Hacker News, MIT Technology Review and Wired.
- The server returns short passages and links, not full articles.
- It runs on one small server with a rate limit, so it can be slow or briefly unavailable.
