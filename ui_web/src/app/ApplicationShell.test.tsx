import { strategyRoutesFixture } from '../../tests/static/strategyRoutesFixture'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import ApplicationShell from './ApplicationShell'
import AppUiProvider from './AppUiProvider'

afterEach(cleanup)
it('orders areas and directly exposes implemented studies with selection and collapse', () => {
  const navigate = vi.fn()
  const { container, rerender } = render(<AppUiProvider>
    <ApplicationShell strategies={strategyRoutesFixture} path="/research/v2/futures-basis/annualized-basis-distribution" href={path => path} navigate={navigate}
      header={null}>Study</ApplicationShell>
  </AppUiProvider>)
  const menu = screen.getByRole('menu', { name: '业务导航' })
  expect([...menu.children].map(item => item.textContent)).toEqual([
    '日常数据', expect.stringContaining('研究 V2'), '回测', '策略',
  ])
  expect(container.querySelector('.ant-menu-item-selected')?.textContent).toBe('Annualized Basis Distribution')
  expect(screen.getByRole('link', { name: '研究 V2' }).getAttribute('href')).toBe('/research/v2')
  expect(screen.getByRole('link', { name: 'Futures Basis' }).getAttribute('href')).toBe('/research/v2/futures-basis')
  fireEvent.click(screen.getByRole('link', { name: '研究总览' }))
  expect(navigate).toHaveBeenCalledWith('/research/v2')
  fireEvent.click(screen.getByRole('button', { name: '折叠导航' }))
  expect(screen.getByRole('button', { name: '展开导航' }).getAttribute('aria-expanded')).toBe('false')
  fireEvent.click(screen.getByRole('button', { name: '展开导航' }))
  rerender(<AppUiProvider>
    <ApplicationShell strategies={strategyRoutesFixture} path="/data" href={path => path} navigate={navigate} header={null}>Data</ApplicationShell>
  </AppUiProvider>)
  expect(container.querySelector('.ant-menu-item-selected')?.textContent).toBe('数据总览')
})
it('composes arbitrary header/content and receives runtime-specific navigation hrefs', () => {
  const navigate = vi.fn()
  const { container, rerender } = render(<AppUiProvider>
    <ApplicationShell strategies={strategyRoutesFixture} mode="static" path="/data/mo-option-chain" href={path => `#${path}`} navigate={navigate}
      header={<span>Anonymous disclosure</span>}><h1>Injected content</h1></ApplicationShell>
  </AppUiProvider>)
  expect(screen.getByText('Anonymous disclosure')).toBeTruthy()
  expect(screen.getByRole('heading', { name: 'Injected content' })).toBeTruthy()
  expect(container.querySelector('.ant-menu-item-selected')?.textContent).toBe('MO Option Chain')
  const breadcrumb = screen.getByRole('link', { name: '日常数据' })
  expect(breadcrumb.getAttribute('href')).toBe('#/data')
  fireEvent.click(breadcrumb)
  expect(navigate).toHaveBeenCalledWith('/data')
  rerender(<AppUiProvider>
    <ApplicationShell strategies={strategyRoutesFixture} path="/data/mo-option-chain" href={path => path} navigate={navigate}
      header={<span>Production identity</span>}><h1>Other content</h1></ApplicationShell>
  </AppUiProvider>)
  expect(screen.getByRole('link', { name: '日常数据' }).getAttribute('href')).toBe('/data')
  expect(screen.queryByText('Anonymous disclosure')).toBeNull()
  expect(screen.getByText('Production identity')).toBeTruthy()
})

it('groups Backtesting overview and instance with matching icon roles and breadcrumb navigation', () => {
  const navigate = vi.fn()
  const { container } = render(<AppUiProvider>
    <ApplicationShell strategies={strategyRoutesFixture} path="/backtesting/futures-roll-long" href={path => path} navigate={navigate} header={null}>Result</ApplicationShell>
  </AppUiProvider>)
  expect(container.querySelector('.ant-menu-item-selected')?.textContent).toBe('期货展期做多回测')
  const overview = screen.getByRole('link', { name: '回测总览' }).closest('li')!
  const instance = screen.getByRole('link', { name: '期货展期做多回测' }).closest('li')!
  expect(overview.querySelector('[data-icon="appstore"]')).toBeTruthy()
  expect(instance.querySelector('[data-icon="file-text"]')).toBeTruthy()
  fireEvent.click(screen.getByRole('link', { name: '回测' }))
  expect(navigate).toHaveBeenCalledWith('/backtesting')
  fireEvent.click(screen.getByRole('button', { name: '折叠导航' }))
  fireEvent.click(screen.getByRole('button', { name: '展开导航' }))
  expect(screen.getByRole('link', { name: '回测总览' })).toBeTruthy()
})

it('keeps a source link in the shared header', () => {
  const { container } = render(<ApplicationShell strategies={strategyRoutesFixture} path="/data" href={path => path} navigate={vi.fn()} header={null}>Study</ApplicationShell>)
  const link = screen.getByRole('link', { name: '查看源码（GitHub）' })
  expect(link.getAttribute('href')).toBe('https://github.com/ougachakaaa/hg-market-state-lab')
  expect(link.getAttribute('target')).toBe('_blank')
  expect(link.getAttribute('rel')).toBe('noopener noreferrer')
  expect((container.querySelector('.ant-layout-header') as HTMLElement).style.flexShrink).toBe('0')
})

it.each(['production', 'static'] as const)('bounds %s workspace scrolling to Content and navigation', mode => {
  const { container } = render(<ApplicationShell strategies={strategyRoutesFixture} mode={mode} path="/data" href={path => path} navigate={vi.fn()} header={null}>Long content</ApplicationShell>)
  const root = container.firstElementChild as HTMLElement
  expect(['100vh', '100dvh']).toContain(root.style.height)
  expect(root.style.minHeight).toBe('0px')
  expect(root.style.overflow).toBe('hidden')
  const content = container.querySelector('.ant-layout-content') as HTMLElement
  expect(content.style.overflowY).toBe('auto')
  expect(content.style.minHeight).toBe('0px')
  expect(content.style.minWidth).toBe('0px')
  expect(content.style.maxWidth).toBe('1500px')
  const navigation = screen.getByRole('menu', { name: '业务导航' }).parentElement!
  expect(navigation.style.overflowY).toBe('auto')
  expect(navigation.style.minHeight).toBe('0px')
})

it('shows Calendar Spread in both admitted runtimes', () => {
  const props = { strategies: strategyRoutesFixture, path: '/data' as const, href: (path: string) => path, navigate: vi.fn(), header: null, children: 'Content' }
  const { rerender } = render(<ApplicationShell {...props} />)
  expect(screen.getByRole('link', { name: 'Futures Calendar Spread' })).toBeTruthy()
  rerender(<ApplicationShell {...props} mode="static" />)
  expect(screen.getByRole('link', { name: 'Futures Calendar Spread' })).toBeTruthy()
  expect(screen.queryByRole('menuitem', { name: '研究 V2' })).toBeNull()
})

it('renders strategy titles and breadcrumb from the graph-derived routes', () => {
  const [first, second] = strategyRoutesFixture.entries
  const navigate = vi.fn()
  const { container } = render(<ApplicationShell strategies={strategyRoutesFixture} path={second.path}
    href={path => `#${path}`} navigate={navigate} header={null} mode="static">Map</ApplicationShell>)
  expect(container.querySelector('.ant-menu-item-selected')?.textContent).toBe(second.title)
  expect(container.querySelector('.ant-breadcrumb')?.textContent).toMatch(new RegExp(`策略.*${second.title}`))
  const link = screen.getByRole('link', { name: first.title })
  expect(link.getAttribute('href')).toBe(`#${first.path}`)
  fireEvent.click(link)
  expect(navigate).toHaveBeenCalledWith(first.path)
})
