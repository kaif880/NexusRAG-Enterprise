import { useLayoutEffect, useRef } from 'react'
import type { ReactNode, RefObject } from 'react'

export function Modal({ open, onDismiss, labelId, id, className, initialFocus, children }: {
  open: boolean
  onDismiss: () => void
  labelId: string
  id: string
  className: string
  initialFocus?: RefObject<HTMLElement | null>
  children: ReactNode
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)

  useLayoutEffect(() => {
    const dialog = dialogRef.current
    if (open && dialog && !dialog.open) {
      dialog.showModal()
      initialFocus?.current?.focus()
    } else if (!open && dialog?.open) {
      dialog.close()
    }
  }, [open, initialFocus])

  return (
    <dialog ref={dialogRef} className={className} id={id} aria-labelledby={labelId}
      onCancel={(event) => { event.preventDefault(); onDismiss() }}
      onClick={(event) => { if (event.target === event.currentTarget) onDismiss() }}>
      {children}
    </dialog>
  )
}
