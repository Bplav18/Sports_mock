import React, { useMemo, useState } from 'react';
import {
  Activity, ArrowDownRight, ArrowUpRight, Bell, ChevronDown, CircleHelp,
  Clock3, Compass, LayoutDashboard, Search, Settings2, ShieldCheck,
  SlidersHorizontal, Sparkles, Star, Users, Wallet, Zap, Menu, X,
  TrendingUp, ChartNoAxesCombined, CircleDot, Plus, Check
} from 'lucide-react';
import { markets, teams, activity } from './data';

function TeamMark({ code, small = false }) {
  const team = teams.find(t => t.code === code);
  return <span className={`team-mark ${small ? 'small' : ''}`} style={{ '--team': team?.color || '#8b98a7' }}>{code}</span>;
}

function Sidebar({ active, setActive, open, close }) {
  const items = [
    { label: 'Overview', icon: LayoutDashboard },
    { label: 'Player markets', icon: ChartNoAxesCombined },
    { label: 'Team analysis', icon: Users },
    { label: 'My predictions', icon: Star }
  ];
  return <>
    {open && <button className="mobile-scrim" onClick={close} aria-label="Close menu" />}
    <aside className={`sidebar ${open ? 'open' : ''}`}>
      <div className="brand"><div className="brand-icon"><Activity size={19}/></div><div><b>AUCTION<span>IQ</span></b><small>IPL INTELLIGENCE</small></div><button className="icon-btn close-menu" onClick={close}><X size={18}/></button></div>
      <div className="workspace"><div className="workspace-mark">IPL</div><div><b>IPL Auction 2026</b><small>Demo workspace</small></div><ChevronDown size={15}/></div>
      <div className="nav-label">WORKSPACE</div>
      <nav>{items.map(({label, icon: Icon}) => <button key={label} onClick={() => {setActive(label); close();}} className={`nav-item ${active === label ? 'active' : ''}`}><Icon size={17}/>{label}{label === 'My predictions' && <span className="nav-count">0</span>}</button>)}</nav>
      <div className="nav-label tools-label">TOOLS</div>
      <nav>
        <button className="nav-item" onClick={() => setActive('Data explorer')}><Compass size={17}/>Data explorer</button>
        <button className="nav-item" onClick={() => setActive('Model insights')}><Sparkles size={17}/>Model insights</button>
      </nav>
      <div className="sidebar-bottom">
        <div className="help-card"><div className="help-icon"><CircleHelp size={17}/></div><b>New to AuctionIQ?</b><p>See how our predictions and virtual points work.</p><button onClick={() => alert('Guide will be added in a future version.')}>View quick guide <span>↗</span></button></div>
        <button className="profile"><div className="avatar">BA</div><div><b>Guest analyst</b><small>Local preview</small></div><Settings2 size={17}/></button>
      </div>
    </aside>
  </>;
}

function Metric({ label, value, note, icon: Icon, positive }) {
  return <div className="metric-card"><div className="metric-top"><span>{label}</span><span className="metric-icon"><Icon size={16}/></span></div><div className="metric-value">{value}</div><div className={`metric-note ${positive ? 'positive' : ''}`}>{note}</div></div>;
}

function MarketCard({ market, onPredict, watched, onWatch }) {
  const team = teams.find(t => t.code === market.team);
  return <article className="market-card">
    <div className="market-card-top"><div className="player-avatar">{market.player.split(' ').map(x=>x[0]).join('').slice(0,2)}</div><button className={`watch-btn ${watched ? 'watched' : ''}`} onClick={() => onWatch(market.id)} aria-label="Watch player"><Star size={16} fill={watched ? 'currentColor' : 'none'}/></button></div>
    <div className="player-name">{market.player}</div>
    <div className="player-meta">{market.role} <span>·</span> {market.country}</div>
    <div className="market-divider"/>
    <div className="probability-row"><span>Most likely destination</span><span className="probability">{market.probability}%</span></div>
    <div className="team-prediction"><TeamMark code={market.team}/><div className="team-name"><b>{team.name}</b><small>Model's top pick</small></div><span className="change"><TrendingUp size={13}/>{market.change > 0 ? '+' : ''}{market.change}%</span></div>
    <div className="prob-bar"><span style={{width: `${market.probability}%`, background: team.color}}/></div>
    <div className="card-footer"><span className={`confidence ${market.confidence.toLowerCase()}`}><span/> {market.confidence} confidence</span><button className="predict-link" onClick={() => onPredict(market)}>Make prediction <span>→</span></button></div>
  </article>;
}

function PredictionModal({ market, onClose, onSave }) {
  const [team, setTeam] = useState(market.team);
  const [points, setPoints] = useState(100);
  return <div className="modal-backdrop" onClick={onClose}><div className="modal" onClick={e=>e.stopPropagation()}>
    <div className="modal-head"><div><div className="eyebrow">VIRTUAL PREDICTION</div><h2>Who will sign {market.player}?</h2></div><button className="icon-btn" onClick={onClose}><X size={19}/></button></div>
    <p className="modal-description">Choose the franchise you think will acquire this player. This is a points-only demo — no money is involved.</p>
    <label className="field-label">YOUR PICK</label>
    <div className="team-options">{teams.map(t=><button key={t.code} className={`team-option ${team===t.code?'selected':''}`} onClick={()=>setTeam(t.code)}><TeamMark code={t.code} small/><span>{t.code}</span>{team===t.code&&<Check size={14}/>}</button>)}</div>
    <div className="points-heading"><label className="field-label">VIRTUAL POINTS TO COMMIT</label><b>{points} pts</b></div>
    <input className="points-slider" type="range" min="10" max="500" step="10" value={points} onChange={e=>setPoints(Number(e.target.value))}/>
    <div className="slider-labels"><span>10 pts</span><span>500 pts</span></div>
    <button className="primary-btn modal-submit" onClick={()=>onSave({market,team,points})}>Confirm prediction <span>→</span></button>
    <div className="modal-foot"><ShieldCheck size={14}/> No deposits, withdrawals, or real-money wagering.</div>
  </div></div>;
}

export default function App() {
  const [active, setActive] = useState('Overview');
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('All players');
  const [sort, setSort] = useState('Top probability');
  const [watched, setWatched] = useState([]);
  const [modal, setModal] = useState(null);
  const [predictions, setPredictions] = useState([]);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notice, setNotice] = useState('');
  const filtered = useMemo(() => {
    let rows = markets.filter(m => `${m.player} ${m.role} ${m.country} ${m.team}`.toLowerCase().includes(query.toLowerCase()));
    if (filter !== 'All players') rows = rows.filter(m => m.role.toLowerCase().includes(filter.toLowerCase()));
    return [...rows].sort((a,b) => sort === 'Biggest movers' ? Math.abs(b.change)-Math.abs(a.change) : sort === 'Lowest probability' ? a.probability-b.probability : b.probability-a.probability);
  }, [query, filter, sort]);
  const savePrediction = ({market, team, points}) => {
    setPredictions(prev => [...prev, {player: market.player, team, points}]);
    setModal(null);
    setNotice(`Prediction saved: ${market.player} → ${team} · ${points} virtual points`);
    setTimeout(() => setNotice(''), 3500);
  };
  const toggleWatch = id => setWatched(prev => prev.includes(id) ? prev.filter(x=>x!==id) : [...prev,id]);
  return <div className="app-shell">
    <Sidebar active={active} setActive={setActive} open={mobileOpen} close={()=>setMobileOpen(false)}/>
    <main className="main">
      <header className="topbar"><div className="topbar-left"><button className="icon-btn mobile-menu" onClick={()=>setMobileOpen(true)}><Menu size={20}/></button><div className="breadcrumb">Workspace <span>/</span> <b>{active}</b></div></div><div className="topbar-right"><span className="demo-pill"><span/> DEMO DATA</span><button className="icon-btn notification"><Bell size={18}/><i/></button><div className="top-avatar">BA</div></div></header>
      <div className="content">
        <section className="welcome-row"><div><div className="eyebrow"><span className="live-dot"/> AUCTION INTELLIGENCE</div><h1>{active === 'Overview' ? 'Auction overview' : active}</h1><p>Understand player demand, franchise needs, and where the smart money would go.</p></div><button className="secondary-btn" onClick={()=>setNotice('Data refresh is not connected yet. These are illustrative sample predictions.')}><Activity size={15}/> Refresh data</button></section>
        <section className="event-banner"><div className="event-glow"/><div className="event-copy"><div className="event-kicker"><span className="event-tag">UPCOMING EVENT</span><span className="event-season">2026 SEASON</span></div><h2>IPL Player Auction</h2><p>Explore predicted player destinations before the hammer falls.</p><div className="event-details"><span><Clock3 size={14}/> Auction date to be announced</span><span><Users size={14}/> 10 franchises</span><span><Wallet size={14}/> Purse & squad analysis</span></div></div><div className="event-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="auction-ball">IPL</div><div className="art-caption">THE NEXT<br/>BIG SIGNING</div></div></section>
        <section className="metrics-grid"><Metric label="Players tracked" value="282" note="Across all auction sets" icon={Users}/><Metric label="Franchises analyzed" value="10" note="Squad needs & purse balance" icon={ShieldCheck}/><Metric label="Predictions published" value="06" note="Illustrative demo markets" icon={Sparkles}/><Metric label="Your virtual points" value="1,000" note={`${predictions.length} predictions submitted`} icon={Wallet} positive/></section>
        <section className="section-heading"><div><div className="eyebrow">MODEL SIGNALS</div><h2>Player destination markets</h2><p>Model-estimated probability of each player's most likely franchise.</p></div><button className="text-btn" onClick={()=>setActive('Player markets')}>Explore all markets <span>→</span></button></section>
        <section className="market-toolbar"><div className="search-box"><Search size={16}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search players, roles, countries..."/></div><div className="toolbar-controls"><div className="select-wrap"><SlidersHorizontal size={15}/><select value={filter} onChange={e=>setFilter(e.target.value)}><option>All players</option><option>Fast bowler</option><option>All-rounder</option><option>Finisher</option><option>Wicketkeeper</option></select><ChevronDown size={13}/></div><div className="select-wrap"><select value={sort} onChange={e=>setSort(e.target.value)}><option>Top probability</option><option>Biggest movers</option><option>Lowest probability</option></select><ChevronDown size={13}/></div></div></section>
        <section className="market-grid">{filtered.map(m=><MarketCard key={m.id} market={m} onPredict={setModal} watched={watched.includes(m.id)} onWatch={toggleWatch}/>)}</section>
        {filtered.length===0 && <div className="empty-state">No players match your search. Try a different name or filter.</div>}
        <section className="lower-grid"><div className="panel"><div className="panel-heading"><div><div className="eyebrow">LIVE MODEL FEED</div><h3>Recent probability shifts</h3></div><span className="feed-status"><span/> Sample feed</span></div><div className="activity-list">{activity.map((a,i)=><div className="activity-item" key={i}><div className={`activity-icon ${a.up?'up':'down'}`}>{a.up?<ArrowUpRight size={16}/>:<ArrowDownRight size={16}/>}</div><div className="activity-copy"><b>{a.text}</b><span>{a.detail}</span></div><strong className={a.up?'positive':'negative'}>{a.delta}</strong><small>{a.time}</small></div>)}</div></div>
          <div className="panel prediction-panel"><div className="panel-heading"><div><div className="eyebrow">YOUR ACTIVITY</div><h3>My predictions</h3></div><span className="prediction-count">{predictions.length} made</span></div>{predictions.length===0?<div className="no-predictions"><div className="empty-icon"><Star size={20}/></div><b>Your prediction slip is empty</b><p>Pick a player market and make your first prediction using virtual points.</p><button className="text-btn" onClick={()=>document.querySelector('.market-grid')?.scrollIntoView({behavior:'smooth'})}>Browse markets →</button></div>:<div className="prediction-list">{predictions.slice(-3).reverse().map((p,i)=><div className="prediction-line" key={i}><div><b>{p.player}</b><small>Picked {p.team}</small></div><strong>{p.points} pts</strong></div>)}</div>}</div>
        </section>
        <footer><span>AUCTION<span className="footer-accent">IQ</span> <i>·</i> IPL Auction Intelligence</span><span><ShieldCheck size={13}/> Virtual points only. No real-money betting.</span><span>Prototype v0.1</span></footer>
      </div>
    </main>
    {modal && <PredictionModal market={modal} onClose={()=>setModal(null)} onSave={savePrediction}/>}
    {notice && <div className="toast"><Check size={16}/>{notice}</div>}
  </div>;
}