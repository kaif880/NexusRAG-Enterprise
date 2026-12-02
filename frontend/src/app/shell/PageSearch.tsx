import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { ArrowUpRight, Search, X } from 'lucide-react'
import { useNavigate } from 'react-router'
import { Modal } from '../../components/Modal'
import { IconButton } from '../../components/ui'
import { useAuth } from '../../features/auth/auth'
import { canOpenModule, modules } from '../modules'
import type { AppModule } from '../modules'

const resultId = (module: AppModule) => `page-search-option-${module.id}`

export function PageSearch({ open, onDismiss }: { open: boolean; onDismiss: () => void }) {
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const { state } = useAuth()
  const terms = query.toLowerCase().trim().split(/\s+/)
  const results = modules.filter((module) => {
    if (state.kind !== 'authenticated' || !canOpenModule(module, state.user.permissions)) return false
    const { title, summary, section } = module
    const searchable = `${title} ${summary} ${section}`.toLowerCase()
    return terms.every((term) => searchable.includes(term))
  })
  const selected = results[activeIndex]
  const selectedId = selected ? resultId(selected) : undefined

  useEffect(() => {
    if (open && selectedId) document.getElementById(selectedId)?.scrollIntoView?.({ block: 'nearest' })
  }, [open, selectedId])

  function dismiss() {
    setQuery('')
    setActiveIndex(0)
    onDismiss()
  }

  function select(module: AppModule) {
    dismiss()
    void navigate(module.path)
  }

  function handleKeys(event: KeyboardEvent<HTMLInputElement>) {
    if (results.length === 0) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const movement = event.key === 'ArrowDown' ? 1 : -1
      setActiveIndex((index) => (index + movement + results.length) % results.length)
    } else if (event.key === 'Enter' && selected) {
      event.preventDefault()
      select(selected)
    }
  }

  return (
    <Modal id="page-search" labelId="page-search-heading" className="search-dialog" open={open}
      onDismiss={dismiss} initialFocus={inputRef}>
      <div className="search-dialog__body">
        <h2 className="sr-only" id="page-search-heading">Search pages</h2>
        <div className="search-dialog__input">
          <Search size={20} aria-hidden="true" />
          <input ref={inputRef} role="combobox" aria-label="Search workspace and administration pages"
            aria-expanded={open} aria-controls="page-search-results" aria-activedescendant={selectedId}
            aria-autocomplete="list" autoComplete="off" value={query} placeholder="Search pages…"
            onKeyDown={handleKeys} onChange={(event) => { setQuery(event.target.value); setActiveIndex(0) }} />
          <IconButton label="Close search" icon={X} onClick={dismiss} />
        </div>
        <ul role="listbox" id="page-search-results" aria-label="Matching pages" className="search-dialog__results">
          {results.map((module, index) => (
            <li role="option" aria-selected={index === activeIndex} key={module.id} id={resultId(module)}
              onClick={() => select(module)} className="search-result">
              <module.icon size={17} aria-hidden="true" />
              <span><strong>{module.title}</strong><small>{module.section}</small></span>
              <ArrowUpRight size={15} aria-hidden="true" />
            </li>
          ))}
        </ul>
        {results.length === 0 && <p className="search-dialog__empty" role="status">No pages match your search.</p>}
        <div className="search-dialog__help" aria-hidden="true"><kbd>↑</kbd><kbd>↓</kbd> Move <kbd>Enter</kbd> Open <kbd>Esc</kbd> Close</div>
      </div>
    </Modal>
  )
}
