// A self-hosted bordeaux board at board.apphub.work.
// GitHub sign-in needs a GitHub App (docs/github-app.md) and its secrets.
import { bindings, defineConfig, exports, triggers } from 'cf/config'

const name = 'bordeaux'
const object = (exportName: string) => bindings.durableObject({ worker: name, exportName })

export default defineConfig({
  worker: {
    name,
    compatibilityDate: '2026-08-01',
    compatibilityFlags: ['nodejs_compat'],
    entrypoint: 'src/index.ts',
    assets: { runWorkerFirst: true },
    domains: ['board.apphub.work'],
    triggers: [
      triggers.scheduled({ schedule: '*/15 * * * *' }),
      triggers.scheduled({ schedule: '0 4 * * *' }),
    ],
    env: {
      BOARD: object('BoardDO'),
      DIRECTORY: object('DirectoryDO'),
      TAIL: object('TailDO'),
      ASSETS: bindings.assets(),
      CF_VERSION_METADATA: bindings.versionMetadata(),
      FILES: bindings.r2({ name: 'bordeaux-files' }),
      BORDEAUX_URL: bindings.text('https://board.apphub.work'),
      BORDEAUX_GITHUB_ORG: bindings.text(''),
      GITHUB_CLIENT_ID: bindings.text(''),
    },
    exports: {
      BoardDO: exports.durableObject({ storage: 'sqlite' }),
      DirectoryDO: exports.durableObject({ storage: 'sqlite' }),
      TailDO: exports.durableObject({ storage: 'sqlite' }),
    },
  },
})
