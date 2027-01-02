# AI vs AI Arena

Everything here is simulated. No orders are placed, and winning does not show that a strategy or model makes money.

## Shared rules

One simulator (`backend/app/arena/portfolio.py`) runs strategies, AI models and the market reference.

- A decision made after a close fills at the next session's open. Sells go first.
- Long only, no borrowing. Each side costs 15 bps plus 5 bps slippage by default.
- The market reference buys every eligible stock in equal amounts on the first day and holds. It is not the NIFTY index itself.

## Strategy battle

Each strategy uses its own entry, exit and stop signals with default parameters. Free places go to its best-ranked stocks, at an equal share of the account each.

**Score, out of 100**

| Part | Points | Scale |
|---|---|---|
| Return vs market | 40 | 0 at 20 points behind, 20 when level, 40 at 20 points ahead |
| Sharpe ratio | 30 | 0 at -1, 10 at 0, 30 at 2 |
| Worst fall from a peak | 30 | 30 at 0%, 0 at 30% |

The scales are fixed, so a score does not depend on who else took part. A contestant that never trades gets no score.

**Luck check.** Every battle is repeated from five start days in a row. Few wins or a wide range of returns means the result depends on luck. This matters: on NIFTY 50 from July 2026, starting one day later changed the winner.

**Left-out stocks.** A stock with unusable prices for any contestant is left out for all. Without `TEJHQ_API_KEY` that includes every stock with a recent split or bonus.

## AI season

| Contestant | Key in `backend/.env` | Cost |
|---|---|---|
| Nemotron 3 Ultra, Nemotron 3.5 Lightning | `NVIDIA_API_KEY` (one key for both) | Free plan, for testing only |
| Gemini Helium, Gemini 4 Hydrogen | `GEMINI_API_KEY` (one key for both) | Free plan; Google may use the prompts |
| Claude Sonnet | `ANTHROPIC_API_KEY` | Paid |
| OpenAI GPT | `OPENAI_API_KEY` | Paid |

1. Add one or more keys, then run `python -m app.arena.check` from `backend`. It sends each connected model one tiny request and prints whether it answered. Restart the backend.
2. Open **AI season**, choose the models and start.
3. Each trading evening, after prices are published (usually by 7 pm IST), press **Get today's decisions**, or run `python -m app.arena.daily` from `backend`. Windows Task Scheduler can run that command daily at about 20:00.

How it stays fair:

- Every model gets the same prompt, table of indicators, money and limits: at most 10 stocks and 1-20% per purchase.
- Models return orders with reasons. The backend refuses any order that breaks a rule and shows why.
- A decision counts only if it is made before 09:15 IST on the next session, so no model can see its fill price. A missed evening is a day without trades.
- A successful decision is final. A failed call can be retried twice for the same day.
- Only decisions are stored. Holdings and returns are recalculated from them, so nothing a model writes can change its result.
- There are no past-period AI contests, because a model may already know those prices. Scores appear after 20 trading days.

Each decision is one API request per model per day. Free plans have limits, and free models can be retired: the Arena then says so, and a replacement can be set in `.env` for the next season. A provider's charges and data terms apply; the request holds only public market data and the paper portfolio.

## API

All routes need the login token.

| Route | Purpose |
|---|---|
| `GET /api/v1/arena` | Contestants, AI connections, scoring rule |
| `POST /api/v1/arena/battles` | Start a battle; an identical one is reused |
| `GET /api/v1/arena/battles`, `/battles/latest`, `/battles/{id}` | Your battles; progress or results |
| `GET`, `POST /api/v1/arena/season` | View or start your AI season |
| `POST /api/v1/arena/season/decide`, `/season/end` | Ask for today's decisions; end the season |

## Known limits

- Stocks are today's index members, so past battles contain survivorship bias.
- The AI season's market reference follows the current index list, so it can shift slightly when the index changes.
- Without adjusted prices, a split while a model holds a stock looks like a loss. The page warns when that is likely. Set `TEJHQ_API_KEY` before starting a season.
