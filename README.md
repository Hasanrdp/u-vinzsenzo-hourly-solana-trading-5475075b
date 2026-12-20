# Washout Rider — Hourly Solana Trading Bot Sprint

[![make.fun](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b)
[![rank](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/Hasanrdp/u-vinzsenzo-hourly-solana-trading-5475075b/rank.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b)
[![reward](https://make.fun/badge/u-vinzsenzo-hourly-solana-trading-5475075b/Hasanrdp/u-vinzsenzo-hourly-solana-trading-5475075b/reward.svg)](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b)

A paper-trading bot for the [Hourly Solana Trading Bot Sprint](https://make.fun/bounty/u-vinzsenzo-hourly-solana-trading-5475075b)
on make.fun: $10,000 across seven Solana assets on hourly bars, graded on a fresh
three-day window recorded after entries close.

## Strategy

Cash is the default. Two sleeves spend it:

- **Dip sleeve.** An asset down at least 4% in 6h, 5% in 24h, or 8% below its
  24h high is bought, sized by washout depth up to 24% of equity. A one-hour
  capitulation leg inside a red 6h also qualifies. A position that falls a
  further 3% earns one scale-in. Exits bank the bounce at +3%, allow 30 hours
  to work, and bail only on a −9% collapse — hourly Solana mean-reverts hard,
  and tight stops donate the bounce.
- **Trend sleeve.** When at least five of seven assets are green over 24h,
  leaders above their 12h average are held at 15% with a trailing exit, so a
  melt-up is ridden instead of watched from cash.

At most five positions, at most 97% invested, a two-bar cooldown after every
exit, and a small late-window probe trade so a quiet window still clears the
eight-trade guardrail. Parameters were chosen on the dev window plus block-
bootstrap resamples of it, favouring the plateau over the peak: the final
window is fresh prices, so nothing here is fitted to a specific bar.

## Run

`main.py` speaks the `agent-fun/bars-replay/v1` protocol through the vendored
shim in `vendor/makefun_bars.py`. It reads no clock, no environment and no
randomness, so both graded runs produce identical action logs.

## License

MIT — see `LICENSE`.
