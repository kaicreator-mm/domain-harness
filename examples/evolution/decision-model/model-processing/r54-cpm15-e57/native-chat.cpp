// E58 CPU-only native common-chat renderer, exact runtime library; no context or tensors.
#include "llama.h"
#include "chat.h"
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>
#include <stdexcept>
static void req(bool x,const char*m){if(!x)throw std::runtime_error(m);}
static std::string read(const std::string&p){std::ifstream f(p,std::ios::binary);req(bool(f),"READ");return {std::istreambuf_iterator<char>(f),{}};}
static void dump(const std::string&p,const std::string&v){std::ofstream f(p,std::ios::binary);f<<v;req(bool(f),"WRITE");}
static void emit(const llama_vocab*v,const std::string&base,const std::string&s){
 dump(base+".render",s);
 for(bool add:{false,true}){
  std::vector<llama_token> ids(s.size()+16);auto n=llama_tokenize(v,s.data(),s.size(),ids.data(),ids.size(),add,true);req(n>0,"TOKENIZE");
  std::ofstream f(base+(add?".auto":".bare"));for(int i=0;i<n;i++)f<<ids[i]<<"\n";req(bool(f),"TOKENS");
 }
}
int main(int argc,char**argv){try{
 req(argc==4,"ARGS model manifest output");llama_backend_init();
 auto p=llama_model_default_params();p.vocab_only=true;p.n_gpu_layers=0;
 auto*m=llama_model_load_from_file(argv[1],p);req(m,"VOCAB_MODEL");auto*v=llama_model_get_vocab(m);
 req(llama_vocab_get_add_bos(v)&&!llama_vocab_get_add_eos(v)&&llama_vocab_bos(v)==0&&llama_vocab_n_tokens(v)==130560,"BOS_METADATA");
 {
 auto t=common_chat_templates_init(m,"");req(bool(t),"TEMPLATE");
 std::ifstream manifest(argv[2]);std::string id,user,ans;int count=0;
 while(manifest>>id>>user>>ans){
  common_chat_templates_inputs in;in.use_jinja=true;in.enable_thinking=false;in.add_generation_prompt=true;in.chat_template_kwargs["enable_thinking"]="false";in.chat_template_kwargs["preserve_reasoning"]="true";
  common_chat_msg msg;msg.role="user";msg.content=read(user);in.messages.push_back(msg);
  auto prompt=common_chat_templates_apply(t.get(),in).prompt.str();auto base=std::string(argv[3])+"/"+id;
  emit(v,base+".prompt",prompt);
  if(ans!="-"){
   common_chat_msg answer;answer.role="assistant";answer.content=read(ans);in.messages.push_back(answer);in.add_generation_prompt=false;
   auto hist=common_chat_templates_apply(t.get(),in).prompt.str();emit(v,base+".history",hist);
   req(!hist.empty()&&hist.back()=='\n',"TAIL");emit(v,base+".full",hist.substr(0,hist.size()-1));
  }
  count++;
 }
 req(count==8,"COUNT");
 }
 llama_model_free(m);llama_backend_free();std::cout<<"NATIVE_COMMON_CHAT_ROWS=8\n";return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
