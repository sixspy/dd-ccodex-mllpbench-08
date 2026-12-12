(function () {
  window.LedgerDeckView = {
    props: ["refreshTick"],
    data: function () {
      return { rows: [], filter: "", statusFilter: "", loading: false };
    },
    watch: {
      refreshTick: function () {
        this.load();
      },
    },
    mounted: function () {
      this.load();
    },
    methods: {
      load: async function () {
        this.loading = true;
        const res = await window.MllpApi.messages(this.statusFilter);
        this.loading = false;
        if (res.status === 200) {
          this.rows = res.data.rows || [];
        }
      },
      filteredRows: function () {
        const q = this.filter.trim().toLowerCase();
        if (!q) {
          return this.rows;
        }
        return this.rows.filter(function (row) {
          return (
            String(row.control_id).toLowerCase().includes(q) ||
            String(row.message_type).toLowerCase().includes(q)
          );
        });
      },
      landedCount: function () {
        return this.rows.filter(function (r) { return r.status === "landed"; }).length;
      },
    },
    template: `
    <section class="panel ledger-deck">
      <header>
        <h2>落地册甲板</h2>
        <p class="muted">OBR 集号断层组按甲路径连坐作废，不进本册；本册只记合规链路。</p>
        <input v-model="filter" placeholder="按控制号或消息类型筛选" />
        <div class="actions">
          <button :class="{secondary: statusFilter !== ''}" @click="statusFilter=''; load()">全部</button>
          <button :class="{secondary: statusFilter !== 'landed'}" @click="statusFilter='landed'; load()">仅已落地（{{ landedCount() }}）</button>
          <button :class="{secondary: statusFilter !== 'rejected'}" @click="statusFilter='rejected'; load()">仅拒收</button>
        </div>
      </header>
      <table>
        <thead>
          <tr><th>ID</th><th>控制号</th><th>类型</th><th>状态</th><th>路由</th><th>字节</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in filteredRows()" :key="row.id">
            <td>{{ row.id }}</td>
            <td>{{ row.control_id }}</td>
            <td>{{ row.message_type }}</td>
            <td>
              <span :class="row.status === 'rejected' ? 'pill danger' : 'pill ok'">
                {{ row.status_label || row.status }}
              </span>
            </td>
            <td>{{ row.route_profile }}</td>
            <td>{{ row.byte_size }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="loading" class="muted">加载中…</p>
    </section>
    `,
  };
})();
