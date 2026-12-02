import { CircleDot } from 'lucide-react'
import type { AppModule } from '../../app/modules'
import { IconTile, PageHeading, PreviewNotice } from '../../components/ui'

export function ModulePreview({ module }: { module: Extract<AppModule, { capabilities: readonly string[] }> }) {
  return (
    <>
      <PageHeading title={module.title} description={module.summary} preview />
      <PreviewNotice title="This module is unavailable">
        The interface will connect to its services in a later phase.
      </PreviewNotice>
      <section className="panel planned-panel" aria-labelledby="planned-capabilities">
        <div className="panel-heading"><IconTile icon={module.icon} /><h2 id="planned-capabilities">Planned capabilities</h2></div>
        <ul>
          {module.capabilities.map((capability) => (
            <li key={capability}><CircleDot aria-hidden="true" size={15} />{capability}</li>
          ))}
        </ul>
      </section>
    </>
  )
}
