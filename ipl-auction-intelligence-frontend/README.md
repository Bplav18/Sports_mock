# IPL Auction Intelligence — frontend starter

A React + Vite prototype for an IPL player-auction intelligence dashboard.

## What is included
- Dark analytics dashboard inspired by prediction-market interfaces (original branding and layout)
- Player destination market cards with probability and confidence indicators
- Search, role filters, and sorting
- Watchlist toggles
- Virtual-points prediction modal (no money, deposits, or withdrawals)
- Recent model-signal feed and local prediction activity
- Responsive desktop, tablet, and mobile layouts

## Run locally
Requires Node.js 18+.

```bash
npm install
npm run dev
```

Open the local URL printed by Vite, usually http://localhost:5173.

## Important prototype notes
- All player probabilities, movements, team destinations, metrics, and activity are illustrative sample data in `src/data.js`.
- No live auction feed, machine-learning model, authentication, Supabase database, or real-time updates are connected yet.
- Predictions are stored only in React state and disappear on refresh.
- The interface uses virtual points only. It has no real-money wagering or payment functionality.

## Next implementation milestones
1. Confirm the player pool, franchise squad data, purse rules, and auction season.
2. Create Supabase tables for players, franchises, market snapshots, model predictions, and user predictions.
3. Add a Node API for data ingestion and model-serving endpoints.
4. Connect the UI to real persisted data and authentication.
5. Add live auction event updates and prediction scoring.
