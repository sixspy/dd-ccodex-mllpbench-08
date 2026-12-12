(function () {
  window.InboundHallView = {
    props: ["tokenReady"],
    emits: ["ingested"],
    data: function () {
      return {
        payload: "",
        facility: "LAB",
        busy: false,
        lastReports: [],
        hexPreview: "",
        queue: null,
        memory: null,
      };
    },
    mounted: function () {
      this.refreshQueue();
      this.refreshMemory();
    },
    methods: {
      refreshQueue: async function () {
        const res = await window.MllpApi.queueStats();
        if (res.status === 200) {
          this.queue = res.data;
        }
      },
      refreshMemory: async function () {
        const res = await window.MllpApi.stormMemory();
        if (res.status === 200) {
          this.memory = res.data;
        }
      },
      setReports: function (reports) {
        this.lastReports = Array.isArray(reports) ? reports : [reports];
        this.$emit("ingested");
        this.refreshQueue();
        this.refreshMemory();
      },
      submit: async function () {
        if (!this.payload.trim()) {
          return;
        }
        this.busy = true;
        const res = await window.MllpApi.ingestText(this.payload, this.facility);
        this.busy = false;
        if (res.status === 200 && res.data.report) {
          this.setReports(res.data.report);
        }
      },
      loadSample: async function () {
        this.busy = true;
        const res = await window.MllpApi.ingestSample();
        this.busy = false;
        if (res.data && res.data.payload_text) {
          this.payload = res.data.payload_text;
          this.setReports(res.data.report);
        }
      },
      replayBreak: async function () {
        this.busy = true;
        const res = await window.MllpApi.replayCaseObr08();
        this.busy = false;
        if (res.status === 200) {
          this.setReports(res.data.reports);
        }
      },
      replayOk: async function () {
        this.busy = true;
        const res = await window.MllpApi.replayCaseObr08Ok();
        this.busy = false;
        if (res.status === 200) {
          this.setReports(res.data.reports);
        }
      },
      obrLabel: function (report) {
        if (report.group_purged) {
          return "OBR 集号断层 · 整组连坐作废";
        }
        if (report.obr_complete === true) {
          return "OBR 集号齐套";
        }
        if (report.obr_complete === false) {
          return "OBR 集号异常";
        }
        return "无 OBR 集号";
      },
      obrClass: function (report) {
        if (report.group_purged || report.obr_complete === false) {
          return "pill danger";
        }
        if (report.obr_complete === true) {
          return "pill ok";
        }
        return "pill";
      },
    },
    template: `
    <section class="panel inbound-hall">
      <header>
        <h2>入站大厅</h2>
        <p class="muted">粘贴 HL7 文本或加载样本 ORU，经 MLLP 逻辑落册。OBR 集号断层按甲路径整组连坐。</p>
      </header>
      <div class="queue-banner" v-if="queue">
        在途深度：{{ queue.depth }}
        <span :class="queue.soft_green ? 'pill ok' : 'pill warn'">软阈 {{ queue.soft_limit }}</span>
        <span v-if="memory" :class="memory.within_budget ? 'pill ok' : 'pill danger'">
          内存 {{ memory.rss_mb }} / {{ memory.limit_mb }} MB
        </span>
      </div>
      <label>发送设施</label>
      <select v-model="facility">
        <option value="LAB">检验 LAB</option>
        <option value="REG">挂号 REG</option>
        <option value="RIS">放射 RIS</option>
      </select>
      <label>HL7 载荷</label>
      <textarea v-model="payload" rows="12" placeholder="MSH|..."></textarea>
      <div class="actions">
        <button :disabled="busy" @click="submit">提交入站</button>
        <button class="secondary" :disabled="busy" @click="loadSample">注入样本 ORU</button>
        <button class="secondary" :disabled="busy" @click="replayBreak">回放 ML-OBR-08 断层组</button>
        <button class="secondary" :disabled="busy" @click="replayOk">回放集号连续对照组</button>
      </div>
      <div v-if="lastReports.length" class="report-box">
        <h3>处置报告（{{ lastReports.length }} 帧）</h3>
        <div v-for="(rep, idx) in lastReports" :key="idx" class="report-row">
          <p>
            控制号：{{ rep.control_id || '（无控制号）' }}
            <span :class="obrClass(rep)">{{ obrLabel(rep) }}</span>
            <span v-if="rep.obr_set_ids && rep.obr_set_ids.length" class="muted">
              集号窗口 [{{ rep.obr_set_ids.join(', ') }}]
            </span>
          </p>
          <p>状态：{{ rep.status }}
            <span v-if="rep.reject_reason" class="pill danger">拒收廊：{{ rep.reject_reason }}</span>
          </p>
          <p>问题：{{ $root.fmtIssues(rep.issues) }}</p>
        </div>
      </div>
    </section>
    `,
  };
})();
