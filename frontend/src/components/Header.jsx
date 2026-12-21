import React from 'react'
import { ShieldCheck, CircleHelp, Radio, Activity } from 'lucide-react'

export function Header({ connection, provider, providerReady, onHelp, onUsage, onIntelligence }) {
  return <header className="topbar">
    <div className="topbar-inner">
      <div className="brand"><div className="brand-icon"><ShieldCheck size={25} strokeWidth={2.2} /></div>
        <span>Privacy Shield</span></div>
      <div className="header-divider" />
      <span className="workspace-label">Workspace</span>
      <div className="header-actions">
        <span className={'connection ' + (connection === 'online' ? 'online' : '')}>
          <Radio size={14} /> {connection === 'online' ? 'Backend connected' : connection === 'checking' ? 'Connecting' : 'Backend offline'}
        </span>
        <span className="provider-label">{!providerReady ? 'Provider needs configuration' : provider === 'gemini' ? 'Gemini' : provider === 'mock' ? 'Local mock' : 'Provider unknown'}</span>
        <button className="secondary usage-button" onClick={onUsage} disabled={connection !== 'online'}><Activity size={16} /> Usage</button>
        <button className="secondary usage-button" onClick={onIntelligence} disabled={connection !== 'online'}>Intelligence</button>
        <button className="icon-button" onClick={onHelp} aria-label="How Privacy Shield works"><CircleHelp size={19} /></button>
      </div>
    </div>
  </header>
}

