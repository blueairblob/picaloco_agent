import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Explicit, because isolate:false (see vite.config.ts) shares one module graph across files.
afterEach(() => cleanup())
