export const teams = [
  { code: 'CSK', name: 'Chennai Super Kings', color: '#e9b949' },
  { code: 'MI', name: 'Mumbai Indians', color: '#4b8bd8' },
  { code: 'RCB', name: 'Royal Challengers Bengaluru', color: '#e45b5b' },
  { code: 'KKR', name: 'Kolkata Knight Riders', color: '#a88ad8' },
  { code: 'SRH', name: 'Sunrisers Hyderabad', color: '#ed8a43' },
  { code: 'RR', name: 'Rajasthan Royals', color: '#e28ab5' },
  { code: 'DC', name: 'Delhi Capitals', color: '#6c9de2' },
  { code: 'PBKS', name: 'Punjab Kings', color: '#d96a73' },
  { code: 'GT', name: 'Gujarat Titans', color: '#7c91a7' },
  { code: 'LSG', name: 'Lucknow Super Giants', color: '#64b8c9' }
];

export const markets = [
  { id: 1, player: 'Cameron Green', role: 'All-rounder', country: 'Australia', age: 27, base: '₹2.00 Cr', team: 'MI', probability: 72, change: 8.4, confidence: 'High', reason: 'Middle-order power + seam option', demand: 'High' },
  { id: 2, player: 'Rachin Ravindra', role: 'Batting all-rounder', country: 'New Zealand', age: 27, base: '₹1.50 Cr', team: 'CSK', probability: 64, change: 4.1, confidence: 'High', reason: 'Top-order left-hand balance', demand: 'High' },
  { id: 3, player: 'Mitchell Starc', role: 'Fast bowler', country: 'Australia', age: 36, base: '₹2.00 Cr', team: 'RCB', probability: 58, change: -2.3, confidence: 'Medium', reason: 'Left-arm pace and powerplay need', demand: 'Medium' },
  { id: 4, player: 'Shahrukh Khan', role: 'Finisher', country: 'India', age: 31, base: '₹40 L', team: 'PBKS', probability: 51, change: 6.7, confidence: 'Medium', reason: 'Indian lower-order hitting', demand: 'High' },
  { id: 5, player: 'Gerald Coetzee', role: 'Fast bowler', country: 'South Africa', age: 25, base: '₹1.00 Cr', team: 'GT', probability: 43, change: -1.8, confidence: 'Medium', reason: 'Overseas pace depth', demand: 'Medium' },
  { id: 6, player: 'Devon Conway', role: 'Wicketkeeper batter', country: 'New Zealand', age: 35, base: '₹2.00 Cr', team: 'CSK', probability: 39, change: 2.2, confidence: 'Low', reason: 'Experienced opening cover', demand: 'Low' }
];

export const activity = [
  { time: '2 min ago', text: 'Cameron Green', detail: 'MI probability increased', delta: '+8.4%', up: true },
  { time: '8 min ago', text: 'Rachin Ravindra', detail: 'CSK moved into top position', delta: '+4.1%', up: true },
  { time: '14 min ago', text: 'Mitchell Starc', detail: 'RCB probability adjusted', delta: '−2.3%', up: false }
];