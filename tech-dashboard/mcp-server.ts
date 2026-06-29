import { Server } from '@modelcontextprotocol/sdk/server/index.js'
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js'
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from '@modelcontextprotocol/sdk/types.js'
import os from 'os'

// 创建一个简单的 MCP Server
const server = new Server(
  {
    name: 'tech-dashboard-server',
    version: '1.0.0',
  },
  {
    capabilities: {
      tools: {},
    },
  }
)

// 定义可用的工具
server.setRequestHandler(ListToolsRequestSchema, async () => {
  return {
    tools: [
      {
        name: 'get_device_status',
        description: '获取设备状态信息',
        inputSchema: {
          type: 'object',
          properties: {
            deviceId: {
              type: 'string',
              description: '设备ID',
            },
          },
          required: ['deviceId'],
        },
      },
      {
        name: 'get_system_metrics',
        description: '获取系统指标数据',
        inputSchema: {
          type: 'object',
          properties: {
            metricType: {
              type: 'string',
              enum: ['cpu', 'memory', 'network', 'disk'],
              description: '指标类型',
            },
          },
          required: ['metricType'],
        },
      },
      {
        name: 'restart_device',
        description: '重启指定设备',
        inputSchema: {
          type: 'object',
          properties: {
            deviceId: {
              type: 'string',
              description: '设备ID',
            },
          },
          required: ['deviceId'],
        },
      },
    ],
  }
})

// 处理工具调用
server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params

  switch (name) {
    case 'get_device_status': {
      const deviceId = args?.deviceId as string
      return {
        content: [
          {
            type: 'text',
            text: JSON.stringify({
              deviceId,
              status: 'online',
              cpu: 45,
              memory: 62,
              uptime: '15天3小时',
              lastActive: '刚刚',
            }, null, 2),
          },
        ],
      }
    }

    case 'get_system_metrics': {
      const metricType = args?.metricType as string
      let result: any = {}

      switch (metricType) {
        case 'cpu': {
          const cpus = os.cpus()
          const loadAvg = os.loadavg()
          result = {
            model: cpus[0]?.model || 'Unknown',
            cores: cpus.length,
            loadAverage: {
              '1min': loadAvg[0].toFixed(2),
              '5min': loadAvg[1].toFixed(2),
              '15min': loadAvg[2].toFixed(2),
            },
          }
          break
        }
        case 'memory': {
          const total = os.totalmem()
          const free = os.freemem()
          const used = total - free
          result = {
            total: `${(total / 1024 / 1024 / 1024).toFixed(2)}GB`,
            used: `${(used / 1024 / 1024 / 1024).toFixed(2)}GB`,
            free: `${(free / 1024 / 1024 / 1024).toFixed(2)}GB`,
            usage: Math.round((used / total) * 100),
          }
          break
        }
        case 'network': {
          const interfaces = os.networkInterfaces()
          result = {
            hostname: os.hostname(),
            interfaces: Object.keys(interfaces).map(name => ({
              name,
              addresses: interfaces[name]?.map(addr => ({
                address: addr.address,
                family: addr.family,
                internal: addr.internal,
              })),
            })),
          }
          break
        }
        case 'disk': {
          result = {
            platform: os.platform(),
            release: os.release(),
            arch: os.arch(),
            uptime: `${Math.floor(os.uptime() / 3600)}小时`,
          }
          break
        }
      }

      return {
        content: [
          {
            type: 'text',
            text: JSON.stringify(result, null, 2),
          },
        ],
      }
    }

    case 'restart_device': {
      const deviceId = args?.deviceId as string
      return {
        content: [
          {
            type: 'text',
            text: `设备 ${deviceId} 重启指令已发送，预计 30 秒后恢复在线。`,
          },
        ],
      }
    }

    default:
      throw new Error(`未知工具: ${name}`)
  }
})

// 启动 server
async function main() {
  const transport = new StdioServerTransport()
  await server.connect(transport)
  console.error('Tech Dashboard MCP Server 已启动')
}

main().catch(console.error)
