// Browser regression startup only: scan the Online graph, not Demo virtual entries.
import { fileURLToPath } from 'node:url'
import { mergeConfig } from 'vite'
import onlineConfig from '../../vite.config.ts'

const isolated = process.env.LAB_BROWSER_API_ORIGIN
const cacheDir = process.env.LAB_BROWSER_VITE_CACHE
export default mergeConfig({
  ...onlineConfig,
  plugins: isolated ? onlineConfig.plugins?.filter(plugin => !(plugin && 'name' in plugin && plugin.name === 'online-loopback')) : onlineConfig.plugins,
}, {
  ...(cacheDir ? { cacheDir } : {}),
  optimizeDeps: { entries: [fileURLToPath(new URL('../../index.html', import.meta.url))] },
  // Only the isolated acceptance runners set this; other suites keep Online defaults.
  ...(isolated ? {
    server: { proxy: Object.fromEntries(Object.entries(onlineConfig.server!.proxy!).map(([path, proxy]) => [
      path, typeof proxy === 'string' ? isolated : {
        ...proxy, target: isolated,
      },
    ])) },
  } : {}),
})
