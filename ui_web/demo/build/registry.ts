export const registry = [
  {
    bundle_id: 'calendar_spread_daily',
    path: 'calendar_spread_daily.json',
    preset_id: 'calendar_spread_daily',
    result_contract: 'futures_calendar_spread:DailyResponse',
    validator: 'validateCalendarSpreadDaily',
  },
  {
    bundle_id: 'chain',
    path: 'chain.json',
    preset_id: 'chain',
    result_contract: 'mo_option_chain:OptionChainDTO',
    validator: 'validateOptionChain',
  },
  {
    bundle_id: 'expiry_to_M1_v1',
    path: 'expiry_to_M1_v1.json',
    preset_id: 'expiry_to_M1_v1',
    result_contract: 'backtesting:FuturesRollResultResponse.data',
    validator: 'validateEmbeddedBacktestResult',
  },
  {
    bundle_id: 'expiry_to_Q1_v1',
    path: 'expiry_to_Q1_v1.json',
    preset_id: 'expiry_to_Q1_v1',
    result_contract: 'backtesting:FuturesRollResultResponse.data',
    validator: 'validateEmbeddedBacktestResult',
  },
  {
    bundle_id: 'premium',
    path: 'premium.json',
    preset_id: 'premium',
    result_contract: 'mo_option_premium:PremiumPlaneResponse',
    validator: 'validatePremiumPlane',
  },
] as const
export type RegistryEntry = typeof registry[number]
