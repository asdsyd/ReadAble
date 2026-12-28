# ReadAble

Upload a poster, flyer or ad that is hard to read. ReadAble lists what is wrong with it, scores it, and rebuilds it as a clean version you can download.

![ReadAble showing scores, contrast checks, issues and a rebuilt poster for the sample event](docs/screenshot.png)

## What it does

1. **Reads the image.** A vision model extracts the text, colors, logos and readability problems.
2. **Checks contrast in code.** Ratios use the WCAG formula, not the model's guess. Text under 4.5:1 or under 24px (on a 1080px-wide image) is flagged.
3. **Rebuilds the poster** in HTML with one typeface, a clear hierarchy and your brand color, darkened until it passes 4.5:1. Export it as a PNG.
4. **Makes an AI-styled version.** Claude writes the design brief, GPT Image draws it, and Claude reviews the result.

## Run it

You need Python 3.9 or later and an [OpenRouter](https://openrouter.ai/keys) API key. There is nothing to install or build.

```bash
git clone https://github.com/asdsyd/ReadAble.git
cd ReadAble
cp .env.example .env   # then add your key
python3 server.py
```

Open http://localhost:8000. **Try sample** works without a key and costs nothing.

Each uploaded image makes several paid model calls, including image generation, so **set a credit limit on your OpenRouter key**.

## Deploy to Vercel

Import the repo and set `OPENROUTER_API_KEY` as an environment variable.

> [!WARNING]
> A public deployment lets anyone who finds it spend your OpenRouter credits. The API only accepts the models and fields the app uses, limits the size of each request, and rejects calls from other websites, but it has no login or rate limit, and scripts can fake the headers it checks. Use a separate key with a low credit limit, and turn on Vercel's deployment protection or a firewall rate limit.

## Privacy

Uploaded images go to OpenRouter and the model providers it routes to (Google, Anthropic, OpenAI). ReadAble itself does not store them. Don't upload anything confidential.

## Limits

- The scores are a heuristic, not an accessibility certification.
- The vision model can misread text. Check the rebuild against the original before you share it.
- The AI-styled image can contain wrong or invented text.

## Code

| File | What it is |
| --- | --- |
| `index.html` | The whole app: interface, contrast math, rebuild, prompts |
| `server.py` | Local server. Keeps the API key out of the browser |
| `api/` | The same proxy as Vercel functions, plus the allowed models and fields |
| `tests/` | Proxy tests: `python3 -m unittest discover tests` |

## Contributing

Issues and pull requests are welcome. Run the tests before you open a pull request. To report a security problem, use **Report a vulnerability** on the repo's Security tab instead of a public issue.

## License

[MIT](LICENSE). ReadAble is an independent project, not affiliated with or endorsed by Apple, OpenRouter, Google, Anthropic or OpenAI.
