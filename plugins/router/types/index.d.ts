declare module 'claude-code' {
  interface PluginState {
    router: {
      // Ids of the suggestions already made this session, so each is made once.
      shown: string[]
      // Tool calls that came back with an error this session.
      failures: number
    }
  }
}
