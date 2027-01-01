export const Order = z.strictObject({ id: z.uuid() });
export const Line = z.object({
  total: z.number(),
}).strict();
