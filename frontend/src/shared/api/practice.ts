// 每轮练习独享一组处理函数。没有声明的请求一律拒绝，不回退到业务接口。
export function createPracticeApi(
  queries: Record<string, (params: Record<string, unknown>) => unknown[]>,
  commands: Record<string, (body: unknown) => unknown>,
) {
  return {
    async read<T>(path: string, params: object = {}) {
      const query = queries[path]
      if (!query) throw new Error('练习中无法查询此数据')
      const data = query({ ...params }) as T[]
      return { data: [...data], total: data.length }
    },
    async submit<T>(method: string, path: string, body: unknown, _params?: object) {
      const command = commands[method + ' ' + path]
      if (!command) throw new Error('练习中无法执行此操作')
      return command(body) as T
    },
  }
}

export type PracticeApi = ReturnType<typeof createPracticeApi>
