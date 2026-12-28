// A real Claude Sonnet answer, word for word, from the December 2026 eval run
// (question 2 in backend/eval/questions.py). Same shape as an API reply.
export const SAMPLE = {
  question: "Who is buying Letterboxd and for how much?",
  answer: `- **The New York Times Co.** has agreed to take over the film-focused social platform, paying $330 million entirely in cash[1].
- The seller is **Tiny**, a tech holding firm from Canada that gained majority control in 2023[2].
- Users shouldn't expect big changes, as free access and paid tiers both stay, and current leaders, founders included, keep running it separately from Auckland[1].
- Closing is targeted for early 2027 (January to March), with the usual closing adjustments applying[1].`,
  sources: [
    {
      title: "The New York Times is acquiring Letterboxd for $330M",
      url: "https://techcrunch.com/2026/12/07/the-new-york-times-is-acquiring-letterboxd-for-330m/",
      source: "TechCrunch",
      published_at: 1796654125,
    },
    {
      title: "The New York Times is buying Letterboxd for $330 million",
      url: "https://www.theverge.com/entertainment/1051175/new-york-times-letterboxd-acquisition",
      source: "The Verge",
      published_at: 1796650719,
    },
  ],
};
