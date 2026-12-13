# board.apphub.work

This self-hosted board runs the monorepo's `@dosu/bordeaux` source at
https://board.apphub.work.

Create the `bordeaux-files` R2 bucket, then deploy from the repository root:

```bash
pnpm install --frozen-lockfile
pnpm --filter @dosu/bordeaux-board run deploy
```

The GitHub App required for login is not configured yet. Follow
[docs/github-app.md](../../docs/github-app.md) to create it and set its credentials.
