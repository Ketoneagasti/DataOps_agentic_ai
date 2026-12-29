const paths = {
  pulse:"M2 12h5l3-9 4 18 3-9h5",
  box:"M3 13l3-9h12l3 9v7H3z M3 13h5l2 3h4l2-3h5",
  alert:"M12 3 2 20h20L12 3z M12 9v4m0 3v.4",
  high:"m5 12 7-7 7 7M5 19l7-7 7 7",
  user:"M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M3 21v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2m0-11h5",
  refresh:"M20 11a8 8 0 1 0-2 7m2-13v6h-6",
  search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
  arrow:"M5 12h14m-6-6 6 6-6 6",
  send:"M12 20V4m-7 7 7-7 7 7",
  plus:"M5 12h14M12 5v14",
  flask:"M8 3h8m-6 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8",
  star:"M10 3Q10 12 2 13Q10 14 10 22Q11 14 19 13Q11 12 10 3ZM19 2v6m-3-3h6",
  time:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2",
};
export default function Icon({name,size=17}){
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>;
}
