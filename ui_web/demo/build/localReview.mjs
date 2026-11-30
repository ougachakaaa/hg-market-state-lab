import { resolve } from 'node:path'
import { verifyBrowser } from './browserAcceptance.mjs'

const outputIndex = process.argv.indexOf('--output-root')
if (outputIndex !== -1 && !process.argv[outputIndex + 1]) throw new Error('Missing --output-root value')
const outputRoot = outputIndex === -1 ? undefined : resolve(process.argv[outputIndex + 1])
const reviewRoot = outputRoot ? resolve(outputRoot, 'review') : undefined
await verifyBrowser(undefined, { outputRoot, reviewRoot })
