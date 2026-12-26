"""One bounded dependency pass. No Issue creation, deletion, scheduling or release."""
import json, os, subprocess, sys, time
REPO = 'kaicreator-mm/domain-harness'
BASE = 'repos/' + REPO
HEAD = '32218aabff9467d5ffdc028b47dda33f9e099a97'
TASKS = {
  "A01": [
    1957,
    "[Python v0.1.0][A01] 参考行为与比较器",
    []
  ],
  "A02": [
    1958,
    "[Python v0.1.0][A02] 分发骨架与基础值协议",
    [
      "A01"
    ]
  ],
  "B01": [
    1961,
    "[Python v0.1.0][B01] 生命周期",
    [
      "A02"
    ]
  ],
  "B02": [
    1959,
    "[Python v0.1.0][B02] 结构化文件",
    [
      "A02"
    ]
  ],
  "B03": [
    1960,
    "[Python v0.1.0][B03] 有限检索",
    [
      "A02"
    ]
  ],
  "B04": [
    1962,
    "[Python v0.1.0][B04] 受限表达式",
    [
      "A02"
    ]
  ],
  "B05": [
    1963,
    "[Python v0.1.0][B05] 数据库事务",
    [
      "A02"
    ]
  ],
  "B06": [
    1964,
    "[Python v0.1.0][B06] 前台命令",
    [
      "A02"
    ]
  ],
  "B07": [
    1965,
    "[Python v0.1.0][B07] HTTP 边界",
    [
      "A02"
    ]
  ],
  "W01": [
    1966,
    "[Python v0.1.0][W01] 终态与 Actor",
    [
      "A02"
    ]
  ],
  "I01": [
    1967,
    "[Python v0.1.0][I01] 证据与决策",
    [
      "B03"
    ]
  ],
  "W02": [
    1968,
    "[Python v0.1.0][W02] 会话和预算",
    [
      "B02",
      "I01",
      "W01"
    ]
  ],
  "I02": [
    1971,
    "[Python v0.1.0][I02] 澄清与交互",
    [
      "W02"
    ]
  ],
  "M01": [
    1969,
    "[Python v0.1.0][M01] 模型协议",
    [
      "W02",
      "B07"
    ]
  ],
  "M02": [
    1970,
    "[Python v0.1.0][M02] 有限决策",
    [
      "W02"
    ]
  ],
  "N01": [
    1972,
    "[Python v0.1.0][N01] 跨工作流通信",
    [
      "B07",
      "W02"
    ]
  ],
  "W03": [
    1973,
    "[Python v0.1.0][W03] 槽位与动态区域",
    [
      "M01"
    ]
  ],
  "D01": [
    1975,
    "[Python v0.1.0][D01] 持久合同与绑定",
    [
      "B05",
      "W03"
    ]
  ],
  "D02": [
    1974,
    "[Python v0.1.0][D02] 操作意图和权威回读",
    [
      "D01"
    ]
  ],
  "D04": [
    1976,
    "[Python v0.1.0][D04] 记忆投影",
    [
      "D01"
    ]
  ],
  "D03": [
    1978,
    "[Python v0.1.0][D03] 持久执行与等待",
    [
      "D02",
      "D04"
    ]
  ],
  "G01": [
    1977,
    "[Python v0.1.0][G01] 唯一公共入口",
    [
      "B01",
      "B04",
      "B06",
      "D03",
      "I02",
      "M02",
      "N01"
    ]
  ],
  "V01": [
    1979,
    "[Python v0.1.0][V01] 独立行为对照",
    [
      "G01"
    ]
  ],
  "V02": [
    1980,
    "[Python v0.1.0][V02] R6 隔离消费者",
    [
      "G01"
    ]
  ],
  "V03": [
    1981,
    "[Python v0.1.0][V03] 独立安装与交付判定",
    [
      "V01",
      "V02"
    ]
  ]
}


def api(path, parent=None):
    cmd = ['gh','api',BASE+path]
    if parent is not None:
        cmd.extend(['--method','POST','-F','issue_id='+str(parent)])
    return json.loads(subprocess.check_output(cmd))


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def verify():
    require(api('/commits/version/python-v0.1.0')['sha']==HEAD,'version changed')
    items = {}
    for k,(n,title,requires) in TASKS.items():
        issue=api('/issues/'+str(n))
        require(issue['title']==title and issue['state']=='open' and not issue.get('pull_request')
                and issue['number']==n and HEAD in issue['body'] and '#1956' in issue['body'], k)
        items[k]=issue['id']
    require(len(set(items.values()))==len(TASKS)==25,'task ids')
    return items


def links(n,kind):
    rows=api('/issues/'+str(n)+'/dependencies/'+kind+'?per_page=100')
    require(len(rows)<100 and all(x['repository_url'].endswith('/'+REPO) for x in rows),'unexpected page or repo')
    return {x['id'] for x in rows}


def run(apply):
    ids=verify()
    total=0
    for phase in ['scan','apply','verify']:
        if phase=='apply' and not apply:
            continue
        for k,(n,_,deps) in TASKS.items():
            expected={ids[x] for x in deps}
            downstream={ids[x] for x,(_,_,req) in TASKS.items() if k in req}
            actual=links(n,'blocked_by')
            require(actual<=expected,k+' unexpected predecessors')
            if phase=='apply':
                for source in sorted(expected-actual):
                    api('/issues/'+str(n)+'/dependencies/blocked_by',source)
                    time.sleep(1)
                    actual=links(n,'blocked_by')
                    require(source in actual and actual<=expected,k+' edge readback')
            else:
                reverse=links(n,'blocking')
                require(reverse<=downstream,k+' unexpected successors')
                if phase=='verify':
                    require(actual==expected and reverse==downstream,k+' missing edge')
                    total+=len(actual)
            print(phase,k,n,len(actual),len(expected),flush=True)
    require(total==37,'total')
    require(verify()==ids,'identity drift')
    print('NATIVE_DAG_VERIFIED 25 tasks 37 direct edges bidirectional diff=0')


if __name__=='__main__':
    require(sys.argv[1:] in ([],['--apply']),'usage: python edges.py [--apply]')
    run(sys.argv[1:]==['--apply'])
