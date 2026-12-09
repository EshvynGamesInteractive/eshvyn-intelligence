import { render, screen, fireEvent, within } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import { Advertising } from '@/pages/Advertising';
vi.mock('@/lib/auth',()=>({useAuth:()=>({user:{role:'owner'}})}));
const rows = [1,2].map(id=>({id,title:`Creative ${id}`,advertiser:`Studio ${id}`,network:'Meta',format:id===1?'image':'video',source_url:'https://example.com',media_url:'',country:'PK',first_seen:'2026-01-01',last_seen:'2026-01-02',cta:'Install',messaging:'Play now',bookmarked:id===1}));
function setup(route:string) {
 vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify({data:rows}),{headers:{'content-type':'application/json'}})));
 return render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter initialEntries={[route]}><Routes><Route path="/advertising/:section" element={<Advertising/>}/></Routes></MemoryRouter></QueryClientProvider>);
}
it('compares selected creatives and searches by advertiser',async()=>{
 setup('/advertising/comparison');
 fireEvent.click(await screen.findByLabelText('Compare Creative 1'));
 fireEvent.click(screen.getByLabelText('Compare Creative 2'));
 const picked = screen.getByRole('region',{name:'Selected creatives'});
 expect(picked).toHaveTextContent('Studio 1');
 expect(picked).toHaveTextContent('Studio 2');
 expect(within(picked).getAllByRole('button',{name:'Remove'})).toHaveLength(2);
 fireEvent.change(screen.getByLabelText('Search creatives'),{target:{value:'Studio 2'}});
 expect(screen.queryByLabelText('Compare Creative 1')).toBeNull();
});
it('restricts the image page to image records',async()=>{
 setup('/advertising/image');
 expect(await screen.findByLabelText('Compare Creative 1')).toBeInTheDocument();
 expect(screen.queryByLabelText('Compare Creative 2')).toBeNull();
});
it('shows only bookmarked records',async()=>{
 setup('/advertising/bookmarks');
 expect(await screen.findByLabelText('Compare Creative 1')).toBeInTheDocument();
 expect(screen.queryByLabelText('Compare Creative 2')).toBeNull();
});
