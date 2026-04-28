import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

interface Series {
  key: string;
  name: string;
  color: string;
}

interface LinePanelProps {
  title: string;
  data: Record<string, string | number | null>[];
  series: Series[];
  valueSuffix?: string;
}

export function LinePanel({ title, data, series, valueSuffix = "" }: LinePanelProps) {
  return (
    <section className="panel chart-panel">
      <header className="panel-header">
        <h2>{title}</h2>
      </header>
      <div className="chart-frame">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 12, right: 18, bottom: 8, left: 0 }}>
            <CartesianGrid stroke="#e6e0d7" strokeDasharray="3 3" />
            <XAxis dataKey="label" minTickGap={36} tick={{ fontSize: 12 }} />
            <YAxis tick={{ fontSize: 12 }} width={58} />
            <Tooltip
              formatter={(value) => [`${Number(value).toFixed(2)}${valueSuffix}`, ""]}
              labelStyle={{ color: "#2b2925" }}
            />
            {series.map((item) => (
              <Line
                key={item.key}
                type="monotone"
                dataKey={item.key}
                name={item.name}
                stroke={item.color}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
